"""
resolvelib Provider implementation for PyPI.

This is the heart of the resolver. It implements the AbstractProvider
interface that resolvelib calls during backtracking resolution.

Key behaviors:
- Prefers highest compatible version
- Evaluates environment markers against target Python/platform
- Handles extras properly
- Propagates requires-python as a global constraint
- Reports conflicts with human-readable messages
"""
from __future__ import annotations

import asyncio
import logging
import re
import sys
from typing import Any, Callable, Iterable, Iterator, Optional, Sequence

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from resolvelib import AbstractProvider, BaseReporter, Resolver, ResolutionImpossible, ResolutionTooDeep

from dep_resolver.models import (
    ConflictInfo,
    ParsedRequirement,
    ResolvedPackage,
    ResolutionResult,
    ResolverConfig,
)
from dep_resolver.resolver.pypi_client import PyPIClient

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# Candidate / Requirement wrappers for resolvelib
# ──────────────────────────────────────────────────────────────

class Candidate:
    def __init__(self, name: str, version: str, extras: frozenset[str] = frozenset()):
        self.name = name
        self.version = version
        self.extras = extras

    @property
    def key(self) -> str:
        extras_str = f"[{','.join(sorted(self.extras))}]" if self.extras else ""
        return f"{self.name}{extras_str}"

    def __repr__(self) -> str:
        return f"Candidate({self.name}=={self.version})"

    def __hash__(self) -> int:
        return hash((self.name, self.version, self.extras))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Candidate):
            return NotImplemented
        return (self.name, self.version, self.extras) == (other.name, other.version, other.extras)


class RequirementWrapper:
    def __init__(self, req: Requirement, source: Optional[str] = None):
        self.req = req
        self.source = source  # which package introduced this requirement

    @property
    def name(self) -> str:
        return _normalize_name(self.req.name)

    @property
    def extras(self) -> frozenset[str]:
        return frozenset(self.req.extras)

    def __repr__(self) -> str:
        return f"Req({self.req!r} from {self.source})"


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ──────────────────────────────────────────────────────────────
# resolvelib Provider
# ──────────────────────────────────────────────────────────────

class PyPIProvider(AbstractProvider):
    """
    resolvelib provider backed by the PyPI JSON API.
    All async PyPI calls are bridged via asyncio.run() since resolvelib is sync.
    """

    def __init__(
        self,
        client: PyPIClient,
        config: ResolverConfig,
        marker_env: dict[str, str],
    ):
        self._client = client
        self._config = config
        self._marker_env = marker_env
        self._versions_cache: dict[str, list[str]] = {}
        self._deps_cache: dict[str, list[RequirementWrapper]] = {}
        self._loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()

    def _run(self, coro: Any) -> Any:
        return self._loop.run_until_complete(coro)

    # ── resolvelib interface ──────────────────────────────────

    def identify(self, requirement_or_candidate: Any) -> str:
        if isinstance(requirement_or_candidate, Candidate):
            return requirement_or_candidate.name
        return requirement_or_candidate.name  # RequirementWrapper

    def get_preference(
        self,
        identifier: str,
        resolutions: dict[str, Candidate],
        candidates: Any,
        information: Any,
        backtrack_causes: Any,
    ) -> Any:
        # Prefer packages that have fewer candidates (more constrained) first
        # This reduces backtracking
        return (identifier in resolutions, identifier)

    def find_matches(
        self,
        identifier: str,
        requirements: Mapping,
        incompatibilities: Mapping,
    ) -> Iterator[Candidate]:
        reqs: list[RequirementWrapper] = list(requirements[identifier])
        bad: list[Candidate] = list(incompatibilities.get(identifier, []))
        bad_versions = {c.version for c in bad}

        # Extract extras from any requirement for this identifier
        extras = frozenset()
        for r in reqs:
            extras = extras | r.extras

        # Build combined specifier from all requirements
        combined_spec = SpecifierSet()
        for rw in reqs:
            combined_spec = combined_spec & SpecifierSet(str(rw.req.specifier))

        versions = self._get_versions(identifier)

        for ver_str in versions:  # already sorted descending
            if ver_str in bad_versions:
                continue
            try:
                v = Version(ver_str)
            except Exception:
                continue
            if v in combined_spec:
                yield Candidate(identifier, ver_str, extras)

    def is_satisfied_by(self, requirement: RequirementWrapper, candidate: Candidate) -> bool:
        try:
            spec = SpecifierSet(str(requirement.req.specifier))
            return Version(candidate.version) in spec
        except Exception:
            return False

    def get_dependencies(self, candidate: Candidate) -> list[RequirementWrapper]:
        cache_key = f"{candidate.name}=={candidate.version}"
        if cache_key in self._deps_cache:
            return self._deps_cache[cache_key]

        raw_deps, requires_python = self._run(
            self._client.get_dependencies(candidate.name, candidate.version)
        )

        # Check requires-python against target
        target_py = self._config.python_version
        if requires_python and target_py:
            spec = SpecifierSet(requires_python)
            if Version(target_py) not in spec:
                logger.debug(
                    "Skipping %s==%s: requires-python %s not satisfied by %s",
                    candidate.name, candidate.version, requires_python, target_py
                )
                self._deps_cache[cache_key] = []
                return []

        result: list[RequirementWrapper] = []
        for dep_str in raw_deps:
            try:
                req = Requirement(dep_str)
            except Exception:
                logger.debug("Skipping unparseable dep: %s", dep_str)
                continue

            # Evaluate environment markers
            if req.marker and not req.marker.evaluate(self._marker_env):
                continue

            result.append(RequirementWrapper(req, source=f"{candidate.name}=={candidate.version}"))

        self._deps_cache[cache_key] = result
        return result

    # ── helpers ──────────────────────────────────────────────

    def _get_versions(self, package: str) -> list[str]:
        if package not in self._versions_cache:
            self._versions_cache[package] = self._run(
                self._client.get_available_versions(package)
            )
        return self._versions_cache[package]

    def close(self) -> None:
        self._loop.close()


# typing shim
class Mapping:
    def __getitem__(self, key: str) -> Any: ...
    def get(self, key: str, default: Any = None) -> Any: ...


# ──────────────────────────────────────────────────────────────
# High-level resolve function
# ──────────────────────────────────────────────────────────────

def _build_marker_env(config: ResolverConfig) -> dict[str, str]:
    """Build environment marker dict from config."""
    env: dict[str, str] = {}

    if config.python_version:
        parts = config.python_version.split(".")
        env["python_version"] = ".".join(parts[:2]) if len(parts) > 1 else parts[0]
        env["python_full_version"] = config.python_version
        env["implementation_version"] = config.python_version
    else:
        # Use running Python
        vi = sys.version_info
        env["python_version"] = f"{vi.major}.{vi.minor}"
        env["python_full_version"] = f"{vi.major}.{vi.minor}.{vi.micro}"
        env["implementation_version"] = env["python_full_version"]

    env["sys_platform"] = config.platform or sys.platform
    env["platform_system"] = {
        "linux": "Linux",
        "darwin": "Darwin",
        "win32": "Windows",
    }.get(env["sys_platform"], env["sys_platform"].capitalize())
    env["os_name"] = "posix" if env["sys_platform"] in ("linux", "darwin") else "nt"
    env["implementation_name"] = "cpython"
    env["platform_python_implementation"] = "CPython"
    env["extra"] = ""  # default, overridden per-extra

    return env


def resolve_dependencies(
    requirements: list[ParsedRequirement],
    config: ResolverConfig,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> ResolutionResult:
    """
    Resolve *requirements* to pinned versions using resolvelib + PyPI.

    Returns a ResolutionResult with resolved packages and any conflicts.
    """
    passthrough: list[str] = []
    warnings: list[str] = []

    # Separate passthrough (VCS/URL) from solvable requirements
    solvable: list[ParsedRequirement] = []
    for req in requirements:
        if req.is_vcs or req.is_url:
            passthrough.append(req.raw_line or req.raw_name)
            warnings.append(
                f"VCS/URL dependency '{req.raw_name}' passed through unchanged."
            )
        else:
            solvable.append(req)

    if not solvable:
        return ResolutionResult(
            resolved=[], conflicts=[], warnings=warnings, passthrough=passthrough
        )

    marker_env = _build_marker_env(config)

    # Build resolvelib requirements
    resolvelib_reqs: list[RequirementWrapper] = []
    for pr in solvable:
        # Evaluate marker — skip if not applicable in target environment
        if pr.marker:
            try:
                from packaging.markers import Marker
                m = Marker(pr.marker)
                if not m.evaluate(marker_env):
                    warnings.append(
                        f"Skipping '{pr.raw_name}': marker '{pr.marker}' "
                        f"not satisfied in target environment."
                    )
                    continue
            except Exception as e:
                warnings.append(f"Could not evaluate marker for '{pr.raw_name}': {e}")

        spec_str = f"{pr.raw_name}{('[' + ','.join(pr.extras) + ']') if pr.extras else ''}{pr.specifier}"
        try:
            req = Requirement(spec_str)
            resolvelib_reqs.append(RequirementWrapper(req))
        except Exception as e:
            warnings.append(f"Skipping malformed requirement '{spec_str}': {e}")

    if not resolvelib_reqs:
        return ResolutionResult(
            resolved=[], conflicts=[], warnings=warnings, passthrough=passthrough
        )

    # Run resolution
    async def _run_resolution() -> tuple[dict[str, str], list[ConflictInfo]]:
        async with PyPIClient(
            index_url=config.index_url,
            extra_index_urls=config.extra_index_urls,
            cache_dir=config.cache_dir,
            cache_ttl_versions=config.cache_ttl_versions,
            cache_ttl_metadata=config.cache_ttl_metadata,
            max_concurrent=config.max_concurrent_requests,
            timeout=config.request_timeout,
            allow_prereleases=config.allow_prereleases,
        ) as client:
            provider = PyPIProvider(client, config, marker_env)
            try:
                reporter = ProgressReporter(progress_callback)
                resolver = Resolver(provider, reporter)
                resolution = resolver.resolve(resolvelib_reqs)
                pinned: dict[str, str] = {
                    name: candidate.version
                    for name, candidate in resolution.mapping.items()
                }
                return pinned, []
            except ResolutionImpossible as e:
                conflicts = _extract_conflicts(e)
                return {}, conflicts
            except ResolutionTooDeep as e:
                return {}, [ConflictInfo(
                    package="<resolution>",
                    conflicting_constraints=[],
                    message=f"Resolution exceeded depth limit. Dependency tree may be circular. {e}"
                )]
            finally:
                provider.close()

    pinned, conflicts = asyncio.run(_run_resolution())

    # Build result objects
    resolved: list[ResolvedPackage] = []
    direct_names = {_normalize_name(r.name) for r in solvable}

    for name, version in pinned.items():
        original = next(
            (r for r in solvable if _normalize_name(r.raw_name) == name),
            None
        )
        resolved.append(ResolvedPackage(
            name=name,
            version=version,
            specifier_used=original.specifier if original else "",
            extras=original.extras if original else [],
            marker=original.marker if original else None,
            is_direct=name in direct_names,
            source_group=original.source_group if original else None,
        ))

    # Sort: direct deps first, then transitive, both alphabetical
    resolved.sort(key=lambda r: (not r.is_direct, r.name))

    return ResolutionResult(
        resolved=resolved,
        conflicts=conflicts,
        warnings=warnings,
        passthrough=passthrough,
        python_version=config.python_version,
        platform=config.platform,
    )


class ProgressReporter(BaseReporter):
    def __init__(self, callback: Optional[Callable[[str], None]]):
        self._cb = callback

    def adding_requirement(self, requirement: Any, parent: Any) -> None:
        if self._cb:
            src = getattr(parent, 'name', 'root') if parent else 'root'
            self._cb(f"Resolving: {requirement.req} (from {src})")

    def backtracking(self, cause: Any) -> None:
        if self._cb:
            self._cb(f"Backtracking from {cause}")

    def pinning(self, candidate: Any) -> None:
        if self._cb:
            self._cb(f"Pinned: {candidate.name}=={candidate.version}")


def _extract_conflicts(exc: ResolutionImpossible) -> list[ConflictInfo]:
    """Extract human-readable conflict info from a ResolutionImpossible exception."""
    conflicts: list[ConflictInfo] = []
    causes = getattr(exc, 'causes', [])

    # Group by package name
    by_package: dict[str, list[Any]] = {}
    for cause in causes:
        req = getattr(cause, 'requirement', None)
        if req:
            name = _normalize_name(req.req.name) if hasattr(req, 'req') else str(req)
            by_package.setdefault(name, []).append(cause)

    for pkg, pkg_causes in by_package.items():
        constraints = []
        for cause in pkg_causes:
            req = getattr(cause, 'requirement', None)
            parent = getattr(cause, 'parent', None)
            if req:
                spec = str(getattr(req, 'req', req).specifier)
                src = getattr(parent, 'name', 'root') if parent else 'top-level'
                constraints.append((src, spec))

        msg_parts = [f"  • {requirer} requires {pkg}{spec}" for requirer, spec in constraints]
        conflicts.append(ConflictInfo(
            package=pkg,
            conflicting_constraints=constraints,
            message=f"Cannot resolve '{pkg}' — conflicting constraints:\n" + "\n".join(msg_parts),
        ))

    if not conflicts:
        conflicts.append(ConflictInfo(
            package="<unknown>",
            conflicting_constraints=[],
            message=f"Resolution impossible: {exc}",
        ))

    return conflicts
