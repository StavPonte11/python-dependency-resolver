"""httpx-based PyPI JSON API client with caching, retry, and concurrency control."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any, Optional

import httpx
from packaging.version import Version, InvalidVersion

logger = logging.getLogger(__name__)


class PyPIClient:
    """Async PyPI client using httpx with dual-layer caching."""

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
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "PyPIClient":
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    def _disk_cache_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        cache_subdir = self.cache_dir / "pypi"
        cache_subdir.mkdir(parents=True, exist_ok=True)
        filename = hashlib.sha256(key.encode()).hexdigest() + ".json"
        return cache_subdir / filename

    def _get_cache(self, key: str, ttl: int) -> Any | None:
        now = time.time()
        # Memory cache
        if key in self._memory_cache:
            ts, data = self._memory_cache[key]
            if now - ts < ttl:
                return data

        # Disk cache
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

    async def _fetch_json(self, url: str) -> dict | None:
        """Fetch JSON with retry and semaphore."""
        if not self._client:
            return None

        async with self._semaphore:
            delay = 1.0
            for attempt in range(3):
                try:
                    resp = await self._client.get(url)
                    if resp.status_code == 404:
                        return None
                    if resp.status_code == 429:
                        await asyncio.sleep(delay)
                        delay *= 2
                        continue
                    resp.raise_for_status()
                    return resp.json()
                except (httpx.TimeoutException, httpx.HTTPStatusError):
                    if attempt < 2:
                        await asyncio.sleep(delay)
                        delay *= 2
                    else:
                        return None
                except Exception:
                    return None
        return None

    async def _fetch_from_indexes(self, path: str) -> dict | None:
        """Try each index in order, return first successful response."""
        urls = [f"{self.index_url}{path}"]
        for extra in self.extra_index_urls:
            urls.append(f"{extra}{path}")

        for url in urls:
            result = await self._fetch_json(url)
            if result is not None:
                return result
        return None

    async def get_available_versions(self, package: str) -> list[str]:
        """Return versions of a package, sorted newest-first.

        Filters out yanked versions and pre-releases (unless allow_prereleases).
        """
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
            # Skip if all files are yanked
            if files and all(f.get("yanked", False) for f in files):
                continue

            try:
                v = Version(ver_str)
            except InvalidVersion:
                continue

            # Filter pre-releases
            if v.is_prerelease and not self.allow_prereleases:
                continue

            versions.append(ver_str)

        # Sort newest-first
        versions.sort(key=lambda x: Version(x), reverse=True)
        self._set_cache(cache_key, versions)
        return versions

    async def get_dependencies(
        self, package: str, version: str
    ) -> tuple[list[str], str | None]:
        """Return (requires_dist, requires_python) for a specific version."""
        meta = await self.get_version_metadata(package, version)
        if not meta:
            return [], None

        info = meta
        requires_dist = info.get("requires_dist") or []
        requires_python = info.get("requires_python")
        return requires_dist, requires_python

    async def get_version_metadata(
        self, package: str, version: str
    ) -> dict | None:
        """Return the PyPI JSON API 'info' block for package==version."""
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
