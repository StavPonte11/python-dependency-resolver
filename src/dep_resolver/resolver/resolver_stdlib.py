"""Stdlib fallback resolver — no resolvelib dependency.

Greedy algorithm: pick highest satisfying version for each requirement,
then queue transitive deps. 8-depth limit. Accepts _client_class injection.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from packaging.markers import Marker, default_environment

from dep_resolver.models import (
    ConflictInfo,
    ParsedRequirement,
    ResolvedPackage,
    ResolverConfig,
    ResolutionResult,
)

logger = logging.getLogger(__name__)
_MAX_DEPTH = 8


def _build_marker_env(config: ResolverConfig) -> dict[str, str]:
    env = default_environment()
    if config.python_version:
        parts = config.python_version.split(".")
        env["python_version"] = ".".join(parts[:2])
        env["python_full_version"] = config.python_version if len(parts) >= 3 else config.python_version + ".0"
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
        return Marker(marker_str).evaluate(env)
    except Exception:
        return True


def _normalize(name: str) -> str:
    import re
    return re.sub(r"[-_.]+", "-", name).lower()


def resolve_dependencies(
    requirements: list[ParsedRequirement],
    config: ResolverConfig,
    progress_callback: Any = None,
    _client_class: Any = None,
) -> ResolutionResult:
    """Resolve dependencies using a greedy stdlib-only algorithm."""
    if _client_class is None:
        from dep_resolver.resolver.pypi_client_stdlib import PyPIClient
        _client_class = PyPIClient

    env = _build_marker_env(config)
    passthrough: list[str] = []
    to_resolve: list[ParsedRequirement] = []

    for req in requirements:
        if req.is_vcs or req.is_url:
            passthrough.append(req.raw_line or req.name)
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
            resolved_versions: dict[str, str] = {}
            resolved_specifiers: dict[str, str] = {}
            resolved_extras: dict[str, list[str]] = {}
            resolved_markers: dict[str, str | None] = {}
            resolved_groups: dict[str, str | None] = {}
            direct_names: set[str] = set()
            conflicts: list[ConflictInfo] = []
            warnings: list[str] = []

            queue: list[tuple[ParsedRequirement, int, bool]] = [
                (r, 0, True) for r in to_resolve
            ]

            for r in to_resolve:
                direct_names.add(r.name)

            while queue:
                req, depth, is_direct = queue.pop(0)
                name = req.name

                if depth > _MAX_DEPTH:
                    warnings.append(f"Depth limit reached for {name}")
                    continue

                specifier = SpecifierSet(req.specifier) if req.specifier else SpecifierSet()

                if name in resolved_versions:
                    existing_ver = Version(resolved_versions[name])
                    if not specifier.contains(existing_ver):
                        conflicts.append(ConflictInfo(
                            package=name,
                            conflicting_constraints=[
                                ("previous", resolved_specifiers.get(name, "")),
                                ("new", req.specifier),
                            ],
                            message=f"Cannot satisfy {name}{req.specifier}: already resolved to {existing_ver}",
                        ))
                    continue

                versions = await client.get_available_versions(name)
                chosen: str | None = None
                for v_str in versions:
                    v = Version(v_str)
                    if specifier.contains(v):
                        chosen = v_str
                        break

                if chosen is None:
                    if versions:
                        warnings.append(f"No version of {name} satisfies {req.specifier}")
                    else:
                        warnings.append(f"Package {name} not found")
                    continue

                resolved_versions[name] = chosen
                resolved_specifiers[name] = req.specifier
                if is_direct:
                    resolved_extras[name] = req.extras
                    resolved_markers[name] = req.marker
                    resolved_groups[name] = req.source_group

                if progress_callback:
                    progress_callback(f"Resolved {name}=={chosen}")

                requires_dist, requires_python = await client.get_dependencies(name, chosen)

                if requires_python and config.python_version:
                    try:
                        pyver = config.python_version
                        if len(pyver.split(".")) == 2:
                            pyver = pyver + ".0"
                        if not SpecifierSet(requires_python).contains(Version(pyver)):
                            del resolved_versions[name]
                            warnings.append(f"{name}=={chosen} requires Python {requires_python}")
                            continue
                    except Exception:
                        pass

                for dep_str in requires_dist:
                    try:
                        parsed = Requirement(dep_str)
                    except Exception:
                        continue
                    if parsed.marker and not _evaluate_marker(str(parsed.marker), env):
                        continue
                    dep_name = _normalize(parsed.name)
                    queue.append((ParsedRequirement(
                        name=dep_name,
                        raw_name=parsed.name,
                        specifier=str(parsed.specifier),
                        extras=sorted(parsed.extras),
                        marker=str(parsed.marker) if parsed.marker else None,
                    ), depth + 1, False))

            result_pkgs: list[ResolvedPackage] = []
            for name, version in resolved_versions.items():
                result_pkgs.append(ResolvedPackage(
                    name=name,
                    version=version,
                    specifier_used=resolved_specifiers.get(name, ""),
                    extras=resolved_extras.get(name, []),
                    marker=resolved_markers.get(name),
                    is_direct=name in direct_names,
                    source_group=resolved_groups.get(name),
                ))

            result_pkgs.sort(key=lambda p: (not p.is_direct, p.name))
            return ResolutionResult(
                resolved=result_pkgs, conflicts=conflicts, warnings=warnings,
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
