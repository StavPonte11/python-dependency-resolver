"""resolvelib-based dependency resolver (primary).

Implements resolvelib.AbstractProvider for PyPI resolution.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional, Sequence

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from packaging.markers import Marker, default_environment

from resolvelib import AbstractProvider, BaseReporter, Resolver
from resolvelib import ResolutionImpossible, ResolutionTooDeep

from dep_resolver.models import (
    ConflictInfo,
    ParsedRequirement,
    ResolvedPackage,
    ResolverConfig,
    ResolutionResult,
)

logger = logging.getLogger(__name__)


def _build_marker_env(config: ResolverConfig) -> dict[str, str]:
    """Build a marker evaluation environment from config."""
    env = default_environment()
    if config.python_version:
        parts = config.python_version.split(".")
        env["python_version"] = ".".join(parts[:2])
        env["python_full_version"] = config.python_version
        if len(parts) == 2:
            env["python_full_version"] = config.python_version + ".0"
    if config.platform:
        plat = config.platform
        if plat == "linux":
            env["sys_platform"] = "linux"
            env["platform_system"] = "Linux"
            env["os_name"] = "posix"
        elif plat == "darwin":
            env["sys_platform"] = "darwin"
            env["platform_system"] = "Darwin"
            env["os_name"] = "posix"
        elif plat == "win32":
            env["sys_platform"] = "win32"
            env["platform_system"] = "Windows"
            env["os_name"] = "nt"
    return env


def _evaluate_marker(marker_str: str | None, env: dict[str, str]) -> bool:
    if not marker_str:
        return True
    try:
        m = Marker(marker_str)
        return m.evaluate(env)
    except Exception:
        return True


class _Candidate:
    def __init__(self, name: str, version: Version, extras: tuple[str, ...] = ()) -> None:
        self.name = name
        self.version = version
        self.extras = extras

    def __repr__(self) -> str:
        return f"{self.name}=={self.version}"


class _Requirement:
    def __init__(self, name: str, specifier: SpecifierSet, extras: tuple[str, ...] = (),
                 marker: str | None = None, raw_line: str | None = None) -> None:
        self.name = name
        self.specifier = specifier
        self.extras = extras
        self.marker = marker
        self.raw_line = raw_line

    def __repr__(self) -> str:
        return f"{self.name}{self.specifier}"


class PyPIProvider(AbstractProvider):
    def __init__(self, client: Any, config: ResolverConfig,
                 progress_callback: Any = None) -> None:
        self.client = client
        self.config = config
        self.env = _build_marker_env(config)
        self.progress_callback = progress_callback
        self._versions_cache: dict[str, list[str]] = {}
        self._deps_cache: dict[str, tuple[list[str], str | None]] = {}

    def _run(self, coro: Any) -> Any:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        return asyncio.run(coro)

    def identify(self, requirement_or_candidate: Any) -> str:
        return requirement_or_candidate.name.lower()

    def get_preference(self, identifier: str, resolutions: Any,
                       candidates: Any, information: Any, backtrack_causes: Any) -> int:
        if identifier in (r.name.lower() for r in resolutions if hasattr(r, 'name')):
            return 100
        return 0

    def find_matches(self, identifier: str, requirements: Any,
                     incompatibilities: Any) -> list[_Candidate]:
        reqs = list(requirements[identifier])
        if not reqs:
            return []

        if identifier not in self._versions_cache:
            versions = self._run(self.client.get_available_versions(identifier))
            self._versions_cache[identifier] = versions

        versions = self._versions_cache[identifier]
        candidates = []
        for ver_str in versions:
            ver = Version(ver_str)
            ok = True
            for req in reqs:
                if not req.specifier.contains(ver):
                    ok = False
                    break
            if ok:
                bad = False
                for incompat in incompatibilities.get(identifier, []):
                    if hasattr(incompat, 'version') and incompat.version == ver:
                        bad = True
                        break
                if not bad:
                    extras = reqs[0].extras if reqs else ()
                    candidates.append(_Candidate(identifier, ver, extras))

        if self.progress_callback:
            self.progress_callback(f"Found {len(candidates)} candidates for {identifier}")

        return candidates

    def is_satisfied_by(self, requirement: _Requirement, candidate: _Candidate) -> bool:
        if requirement.name.lower() != candidate.name.lower():
            return False
        return requirement.specifier.contains(candidate.version)

    def get_dependencies(self, candidate: _Candidate) -> list[_Requirement]:
        cache_key = f"{candidate.name}:{candidate.version}"
        if cache_key not in self._deps_cache:
            self._deps_cache[cache_key] = self._run(
                self.client.get_dependencies(candidate.name, str(candidate.version))
            )

        requires_dist, requires_python = self._deps_cache[cache_key]

        # Check requires_python
        if requires_python and self.config.python_version:
            try:
                spec = SpecifierSet(requires_python)
                if not spec.contains(Version(self.config.python_version + ".0"
                    if len(self.config.python_version.split(".")) == 2
                    else self.config.python_version)):
                    return []
            except Exception:
                pass

        deps: list[_Requirement] = []
        for dep_str in requires_dist:
            try:
                parsed = Requirement(dep_str)
            except Exception:
                continue

            if parsed.marker and not _evaluate_marker(str(parsed.marker), self.env):
                continue

            deps.append(_Requirement(
                name=parsed.name.lower().replace("_", "-").replace(".", "-"),
                specifier=parsed.specifier,
                extras=tuple(sorted(parsed.extras)),
                marker=str(parsed.marker) if parsed.marker else None,
            ))

        return deps


def resolve_dependencies(
    requirements: list[ParsedRequirement],
    config: ResolverConfig,
    progress_callback: Any = None,
    _client_class: Any = None,
) -> ResolutionResult:
    """Resolve dependencies using resolvelib."""
    if _client_class is None:
        from dep_resolver.resolver.pypi_client import PyPIClient
        _client_class = PyPIClient

    passthrough: list[str] = []
    to_resolve: list[ParsedRequirement] = []
    env = _build_marker_env(config)

    for req in requirements:
        if req.is_vcs or req.is_url:
            passthrough.append(req.raw_line or f"{req.name}")
            continue
        if not _evaluate_marker(req.marker, env):
            continue
        to_resolve.append(req)

    if not to_resolve:
        return ResolutionResult(
            resolved=[], conflicts=[], warnings=[], passthrough=passthrough,
            python_version=config.python_version, platform=config.platform,
        )

    client = _client_class(
        index_url=config.index_url,
        extra_index_urls=config.extra_index_urls,
        cache_dir=config.cache_dir,
        cache_ttl_versions=config.cache_ttl_versions,
        cache_ttl_metadata=config.cache_ttl_metadata,
        max_concurrent=config.max_concurrent_requests,
        timeout=config.request_timeout,
        allow_prereleases=config.allow_prereleases,
    )

    async def _run() -> ResolutionResult:
        async with client:
            provider = PyPIProvider(client, config, progress_callback)
            reporter = BaseReporter()
            resolver = Resolver(provider, reporter)

            reqs = []
            direct_names: set[str] = set()
            direct_specifiers: dict[str, str] = {}
            direct_extras: dict[str, list[str]] = {}
            direct_markers: dict[str, str | None] = {}
            direct_groups: dict[str, str | None] = {}

            for r in to_resolve:
                reqs.append(_Requirement(
                    name=r.name,
                    specifier=SpecifierSet(r.specifier),
                    extras=tuple(r.extras),
                    marker=r.marker,
                ))
                direct_names.add(r.name)
                direct_specifiers[r.name] = r.specifier
                direct_extras[r.name] = r.extras
                direct_markers[r.name] = r.marker
                direct_groups[r.name] = r.source_group

            try:
                result = resolver.resolve(reqs, max_rounds=200)
            except ResolutionImpossible as e:
                conflicts = []
                for cause in e.causes:
                    req = cause.requirement
                    parent = cause.parent
                    pkg = req.name if hasattr(req, 'name') else str(req)
                    parent_name = parent.name if parent and hasattr(parent, 'name') else "root"
                    spec = str(req.specifier) if hasattr(req, 'specifier') else ""
                    conflicts.append(ConflictInfo(
                        package=pkg,
                        conflicting_constraints=[(parent_name, spec)],
                        message=f"Cannot satisfy {pkg}{spec} (required by {parent_name})",
                    ))
                return ResolutionResult(
                    resolved=[], conflicts=conflicts, warnings=[],
                    passthrough=passthrough,
                    python_version=config.python_version, platform=config.platform,
                )
            except ResolutionTooDeep:
                return ResolutionResult(
                    resolved=[], conflicts=[],
                    warnings=["Resolution too deep — partial result"],
                    passthrough=passthrough,
                    python_version=config.python_version, platform=config.platform,
                )

            resolved: list[ResolvedPackage] = []
            for name, candidate in result.mapping.items():
                if isinstance(name, str):
                    is_direct = name in direct_names
                    resolved.append(ResolvedPackage(
                        name=name,
                        version=str(candidate.version),
                        specifier_used=direct_specifiers.get(name, ""),
                        extras=direct_extras.get(name, []),
                        marker=direct_markers.get(name),
                        is_direct=is_direct,
                        source_group=direct_groups.get(name),
                    ))

            resolved.sort(key=lambda p: (not p.is_direct, p.name))
            return ResolutionResult(
                resolved=resolved, conflicts=[], warnings=[],
                passthrough=passthrough,
                python_version=config.python_version, platform=config.platform,
            )

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, _run()).result()
    return asyncio.run(_run())
