"""stdlib-based PyPI JSON API client fallback (no httpx dependency).

Uses urllib.request with asyncio.run_in_executor for async interface.
Identical public API to pypi_client.py.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Optional

from packaging.version import Version, InvalidVersion

logger = logging.getLogger(__name__)


class PyPIClient:
    """Sync-over-async PyPI client using urllib.request."""

    def __init__(
        self,
        index_url: str = "https://pypi.org",
        extra_index_urls: list[str] | None = None,
        cache_dir: Path | None = None,
        cache_ttl_versions: int = 3600,
        cache_ttl_metadata: int = 86400,
        max_concurrent: int = 10,
        timeout: int = 15,
        allow_prereleases: bool = False,
    ) -> None:
        self.index_url = index_url.rstrip("/")
        self.extra_index_urls = [u.rstrip("/") for u in (extra_index_urls or [])]
        self.cache_dir = cache_dir
        self.cache_ttl_versions = cache_ttl_versions
        self.cache_ttl_metadata = cache_ttl_metadata
        self.allow_prereleases = allow_prereleases
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._memory_cache: dict[str, tuple[float, Any]] = {}

    async def __aenter__(self) -> "PyPIClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        pass

    def _disk_cache_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        cache_subdir = self.cache_dir / "pypi"
        cache_subdir.mkdir(parents=True, exist_ok=True)
        filename = hashlib.sha256(key.encode()).hexdigest() + ".json"
        return cache_subdir / filename

    def _get_cache(self, key: str, ttl: int) -> Any | None:
        now = time.time()
        if key in self._memory_cache:
            ts, data = self._memory_cache[key]
            if now - ts < ttl:
                return data
        disk_path = self._disk_cache_path(key)
        if disk_path and disk_path.exists():
            try:
                raw = json.loads(disk_path.read_text(encoding="utf-8"))
                if now - raw["ts"] < ttl:
                    self._memory_cache[key] = (raw["ts"], raw["data"])
                    return raw["data"]
            except Exception:
                pass
        return None

    def _set_cache(self, key: str, data: Any) -> None:
        now = time.time()
        self._memory_cache[key] = (now, data)
        disk_path = self._disk_cache_path(key)
        if disk_path:
            try:
                disk_path.write_text(
                    json.dumps({"ts": now, "data": data}),
                    encoding="utf-8",
                )
            except Exception:
                pass

    def _sync_fetch(self, url: str) -> dict | None:
        """Synchronous JSON fetch with retry."""
        delay = 1.0
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"Accept": "application/json", "User-Agent": "dep-resolver/1.0"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    if resp.status == 404:
                        return None
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code == 429 and attempt < 2:
                    time.sleep(delay)
                    delay *= 2
                    continue
                return None
            except Exception:
                if attempt < 2:
                    time.sleep(delay)
                    delay *= 2
                else:
                    return None
        return None

    async def _fetch_json(self, url: str) -> dict | None:
        """Run sync fetch in executor."""
        loop = asyncio.get_event_loop()
        async with self._semaphore:
            return await loop.run_in_executor(None, self._sync_fetch, url)

    async def _fetch_from_indexes(self, path: str) -> dict | None:
        urls = [f"{self.index_url}{path}"]
        for extra in self.extra_index_urls:
            urls.append(f"{extra}{path}")
        for url in urls:
            result = await self._fetch_json(url)
            if result is not None:
                return result
        return None

    async def get_available_versions(self, package: str) -> list[str]:
        """Return versions sorted newest-first, filtering yanked and pre-releases."""
        cache_key = f"pkg:{package.lower()}"
        cached = self._get_cache(cache_key, self.cache_ttl_versions)
        if cached is not None:
            return cached

        data = await self._fetch_from_indexes(f"/pypi/{package}/json")
        if not data:
            return []

        releases = data.get("releases", {})
        versions: list[str] = []
        for ver_str, files in releases.items():
            if files and all(f.get("yanked", False) for f in files):
                continue
            try:
                v = Version(ver_str)
            except InvalidVersion:
                continue
            if v.is_prerelease and not self.allow_prereleases:
                continue
            versions.append(ver_str)

        versions.sort(key=lambda x: Version(x), reverse=True)
        self._set_cache(cache_key, versions)
        return versions

    async def get_dependencies(
        self, package: str, version: str
    ) -> tuple[list[str], str | None]:
        """Return (requires_dist, requires_python)."""
        meta = await self.get_version_metadata(package, version)
        if not meta:
            return [], None
        requires_dist = meta.get("requires_dist") or []
        requires_python = meta.get("requires_python")
        return requires_dist, requires_python

    async def get_version_metadata(
        self, package: str, version: str
    ) -> dict | None:
        """Return the PyPI JSON API info block."""
        cache_key = f"ver:{package.lower()}:{version}"
        cached = self._get_cache(cache_key, self.cache_ttl_metadata)
        if cached is not None:
            return cached
        data = await self._fetch_from_indexes(f"/pypi/{package}/{version}/json")
        if not data:
            return None
        info = data.get("info", {})
        self._set_cache(cache_key, info)
        return info
