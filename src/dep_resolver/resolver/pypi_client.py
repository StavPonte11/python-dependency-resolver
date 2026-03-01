"""
Async PyPI client with aggressive caching and private index support.

Uses PyPI JSON API:
  GET /pypi/{package}/json              → all versions + latest metadata
  GET /pypi/{package}/{version}/json    → specific version metadata

Supports:
- Custom index URLs (Artifactory, devpi, etc.)
- Persistent disk cache (SQLite via diskcache)
- Concurrent requests with semaphore
- Yanked version detection
- Exponential backoff retry
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)


def _default_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "dep-resolver"


class PyPIClient:
    """
    Async client for the PyPI JSON API.
    Handles caching, retries, private indexes, and concurrency limiting.
    """

    def __init__(
        self,
        index_url: str = "https://pypi.org",
        extra_index_urls: Optional[list[str]] = None,
        cache_dir: Optional[Path] = None,
        cache_ttl_versions: int = 3600,
        cache_ttl_metadata: int = 86400,
        max_concurrent: int = 10,
        timeout: int = 15,
        allow_prereleases: bool = False,
    ):
        self.index_url = index_url.rstrip("/")
        self.extra_index_urls = [u.rstrip("/") for u in (extra_index_urls or [])]
        self.cache_dir = cache_dir or _default_cache_dir()
        self.cache_ttl_versions = cache_ttl_versions
        self.cache_ttl_metadata = cache_ttl_metadata
        self.allow_prereleases = allow_prereleases
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
        self._cache: dict[str, tuple[float, Any]] = {}  # in-memory layer
        self._disk_cache_dir = self.cache_dir / "pypi"
        self._disk_cache_dir.mkdir(parents=True, exist_ok=True)

    async def __aenter__(self) -> "PyPIClient":
        self._client = httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=True,
            headers={"Accept": "application/json", "User-Agent": "dep-resolver/1.0"},
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    # ──────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────

    async def get_available_versions(self, package: str) -> list[str]:
        """
        Return all non-yanked versions of *package* sorted descending (newest first).
        Pre-releases are included only if allow_prereleases is True.
        """
        data = await self._fetch_package_json(package)
        if data is None:
            return []

        from packaging.version import Version, InvalidVersion

        versions: list[Version] = []
        releases = data.get("releases", {}) or data.get("versions", {})

        for ver_str, files in releases.items():
            try:
                v = Version(ver_str)
            except InvalidVersion:
                continue

            # Skip if all files are yanked
            if files and all(f.get("yanked", False) for f in files):
                logger.debug("Skipping yanked version %s==%s", package, ver_str)
                continue

            if v.is_prerelease and not self.allow_prereleases:
                continue
            versions.append(v)

        versions.sort(reverse=True)
        return [str(v) for v in versions]

    async def get_version_metadata(self, package: str, version: str) -> Optional[dict[str, Any]]:
        """
        Return the metadata dict for a specific package version.
        Returns None if version not found.
        """
        data = await self._fetch_version_json(package, version)
        if data is None:
            return None
        return data.get("info", {})

    async def get_dependencies(
        self, package: str, version: str
    ) -> tuple[list[str], Optional[str]]:
        """
        Return (requires_dist, requires_python) for a specific version.
        requires_dist is a list of PEP 508 dependency strings.
        """
        meta = await self.get_version_metadata(package, version)
        if meta is None:
            return [], None
        requires_dist = meta.get("requires_dist") or []
        requires_python = meta.get("requires_python")
        return requires_dist, requires_python

    # ──────────────────────────────────────────────────────────
    # Internal fetch + cache helpers
    # ──────────────────────────────────────────────────────────

    async def _fetch_package_json(self, package: str) -> Optional[dict[str, Any]]:
        """Fetch /pypi/{package}/json with caching across all configured indexes."""
        cache_key = f"pkg:{package}:pre={int(self.allow_prereleases)}"
        cached = self._read_cache(cache_key, self.cache_ttl_versions)
        if cached is not None:
            return cached

        # Try primary index, then extras
        for base_url in [self.index_url] + self.extra_index_urls:
            url = f"{base_url}/pypi/{package}/json"
            data = await self._get_json(url)
            if data is not None:
                self._write_cache(cache_key, data)
                return data

        logger.warning("Package '%s' not found on any configured index.", package)
        return None

    async def _fetch_version_json(
        self, package: str, version: str
    ) -> Optional[dict[str, Any]]:
        """Fetch /pypi/{package}/{version}/json — immutable, long TTL."""
        cache_key = f"ver:{package}:{version}"
        cached = self._read_cache(cache_key, self.cache_ttl_metadata)
        if cached is not None:
            return cached

        for base_url in [self.index_url] + self.extra_index_urls:
            url = f"{base_url}/pypi/{package}/{version}/json"
            data = await self._get_json(url)
            if data is not None:
                self._write_cache(cache_key, data)
                return data

        return None

    async def _get_json(self, url: str, retries: int = 3) -> Optional[dict[str, Any]]:
        """HTTP GET with semaphore, retry and exponential backoff."""
        assert self._client is not None, "Use PyPIClient as async context manager"
        async with self._semaphore:
            delay = 1.0
            for attempt in range(retries):
                try:
                    resp = await self._client.get(url)
                    if resp.status_code == 200:
                        return resp.json()
                    elif resp.status_code == 404:
                        return None
                    elif resp.status_code == 429:
                        logger.warning("Rate limited by PyPI, waiting %.1fs", delay)
                        await asyncio.sleep(delay)
                        delay *= 2
                    else:
                        logger.warning("HTTP %s for %s", resp.status_code, url)
                        return None
                except httpx.TimeoutException:
                    logger.warning("Timeout fetching %s (attempt %d)", url, attempt + 1)
                    if attempt < retries - 1:
                        await asyncio.sleep(delay)
                        delay *= 2
                except httpx.RequestError as e:
                    logger.warning("Request error for %s: %s", url, e)
                    return None
            return None

    # ──────────────────────────────────────────────────────────
    # Disk cache (simple JSON files)
    # ──────────────────────────────────────────────────────────

    def _cache_path(self, key: str) -> Path:
        safe = hashlib.sha256(key.encode()).hexdigest()
        return self._disk_cache_dir / f"{safe}.json"

    def _read_cache(self, key: str, ttl: int) -> Optional[Any]:
        # Memory cache first
        if key in self._cache:
            ts, data = self._cache[key]
            if time.time() - ts < ttl:
                return data
            del self._cache[key]

        # Disk cache
        path = self._cache_path(key)
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if time.time() - payload["ts"] < ttl:
                    self._cache[key] = (payload["ts"], payload["data"])
                    return payload["data"]
            except (json.JSONDecodeError, KeyError):
                path.unlink(missing_ok=True)
        return None

    def _write_cache(self, key: str, data: Any) -> None:
        ts = time.time()
        self._cache[key] = (ts, data)
        path = self._cache_path(key)
        try:
            path.write_text(
                json.dumps({"ts": ts, "data": data}),
                encoding="utf-8",
            )
        except OSError as e:
            logger.debug("Could not write cache for %s: %s", key, e)

    def clear_cache(self) -> None:
        """Wipe all cached data."""
        self._cache.clear()
        for f in self._disk_cache_dir.glob("*.json"):
            f.unlink(missing_ok=True)
        logger.info("Cache cleared at %s", self._disk_cache_dir)
