"""
Parser for pyproject.toml files.

Supports:
- PEP 621  [project] dependencies  +  [project.optional-dependencies]
- Poetry   [tool.poetry.dependencies]  +  [tool.poetry.group.X.dependencies]
- Detects requires-python and uses it as a global Python constraint
- Returns ParsedRequirement objects identical to the requirements.txt parser
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ImportError:
            raise ImportError(
                "Python < 3.11 requires 'tomli' to parse pyproject.toml. "
                "Install it with: pip install tomli"
            )

from packaging.requirements import Requirement, InvalidRequirement
from packaging.version import Version

from dep_resolver.models import ParsedRequirement


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ────────────────────────────────────────────────────────────
# Public entry point
# ────────────────────────────────────────────────────────────

def parse_pyproject_toml(
    path: Path,
    *,
    include_groups: Optional[list[str]] = None,   # poetry groups / optional-dep groups
    include_optional: bool = False,
) -> tuple[list[ParsedRequirement], Optional[str]]:
    """
    Parse a pyproject.toml file.

    Returns:
        (requirements, requires_python)
        requires_python e.g. ">=3.9"
    """
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    # Try PEP 621 first, then Poetry
    if "project" in data:
        return _parse_pep621(data, include_groups=include_groups, include_optional=include_optional)
    elif "tool" in data and "poetry" in data.get("tool", {}):
        return _parse_poetry(data["tool"]["poetry"], include_groups=include_groups)
    else:
        raise ValueError(
            "pyproject.toml has no [project] or [tool.poetry] section. "
            "Cannot determine dependencies."
        )


# ────────────────────────────────────────────────────────────
# PEP 621
# ────────────────────────────────────────────────────────────

def _parse_pep621(
    data: dict[str, Any],
    *,
    include_groups: Optional[list[str]],
    include_optional: bool,
) -> tuple[list[ParsedRequirement], Optional[str]]:
    project = data["project"]
    requires_python: Optional[str] = project.get("requires-python")

    results: list[ParsedRequirement] = []

    # Core dependencies
    for dep_str in project.get("dependencies", []):
        results.append(_parse_pep508(dep_str))

    # Optional dependency groups
    optional_deps: dict[str, list[str]] = project.get("optional-dependencies", {})
    groups_to_include = set(include_groups or [])
    if include_optional:
        groups_to_include |= set(optional_deps.keys())

    for group_name, deps in optional_deps.items():
        if group_name in groups_to_include:
            for dep_str in deps:
                req = _parse_pep508(dep_str)
                req.source_group = group_name
                results.append(req)

    return results, requires_python


# ────────────────────────────────────────────────────────────
# Poetry
# ────────────────────────────────────────────────────────────

def _parse_poetry(
    poetry: dict[str, Any],
    *,
    include_groups: Optional[list[str]],
) -> tuple[list[ParsedRequirement], Optional[str]]:
    results: list[ParsedRequirement] = []
    requires_python: Optional[str] = None

    # Main dependencies
    main_deps = poetry.get("dependencies", {})
    python_constraint = main_deps.pop("python", None)
    if python_constraint:
        requires_python = _poetry_version_to_pep440(str(python_constraint))

    for name, spec in main_deps.items():
        req = _parse_poetry_dep(name, spec)
        if req:
            results.append(req)

    # Dev dependencies (legacy flat format)
    dev_deps = poetry.get("dev-dependencies", {})
    if include_groups and "dev" in include_groups:
        for name, spec in dev_deps.items():
            req = _parse_poetry_dep(name, spec)
            if req:
                req.source_group = "dev"
                results.append(req)

    # New group format: [tool.poetry.group.X.dependencies]
    groups = poetry.get("group", {})
    include_groups_set = set(include_groups or [])
    for group_name, group_data in groups.items():
        if group_name in include_groups_set:
            for name, spec in group_data.get("dependencies", {}).items():
                req = _parse_poetry_dep(name, spec)
                if req:
                    req.source_group = group_name
                    results.append(req)

    return results, requires_python


def _parse_poetry_dep(name: str, spec: Any) -> Optional[ParsedRequirement]:
    """Convert a Poetry dependency spec into a ParsedRequirement."""
    normalized = _normalize_name(name)

    # Skip python itself
    if normalized == "python":
        return None

    # Simple string: "^1.2", ">=1.0,<2.0", "*"
    if isinstance(spec, str):
        specifier = _poetry_version_to_pep440(spec)
        return ParsedRequirement(
            name=normalized,
            raw_name=name,
            specifier=specifier,
        )

    # Table: {version = "^1.2", optional = true, extras = [...], markers = "..."}
    if isinstance(spec, dict):
        # Path / git dependencies — pass through
        if "path" in spec or "git" in spec or "url" in spec:
            is_vcs = "git" in spec
            is_url = "url" in spec
            return ParsedRequirement(
                name=normalized,
                raw_name=name,
                specifier="",
                is_vcs=is_vcs,
                is_url=is_url,
                raw_line=str(spec),
            )

        version_str = spec.get("version", "*")
        specifier = _poetry_version_to_pep440(str(version_str))
        extras = spec.get("extras", [])
        markers = spec.get("markers") or spec.get("python")
        marker_str: Optional[str] = None
        if markers:
            # Poetry uses python = ">=3.8" shorthand — convert to PEP 508 marker
            if re.match(r"^[><=!^~]", str(markers)):
                marker_str = f'python_version{markers}'
            else:
                marker_str = str(markers)

        return ParsedRequirement(
            name=normalized,
            raw_name=name,
            specifier=specifier,
            extras=sorted(extras),
            marker=marker_str,
        )

    # Array of version constraints: [{version = ">=1.0", python = "<3.9"}, ...]
    if isinstance(spec, list):
        parts = []
        for item in spec:
            if isinstance(item, dict):
                v = item.get("version", "*")
                parts.append(_poetry_version_to_pep440(str(v)))
        combined = ",".join(p for p in parts if p)
        return ParsedRequirement(
            name=normalized,
            raw_name=name,
            specifier=combined,
        )

    return None


_CARET_RE = re.compile(r"^\^(.+)$")
_TILDE_RE = re.compile(r"^~(.+)$")


def _poetry_version_to_pep440(spec: str) -> str:
    """
    Convert Poetry version constraints to PEP 440 specifiers.

    ^1.2.3  →  >=1.2.3,<2.0.0
    ^0.2.3  →  >=0.2.3,<0.3.0
    ^0.0.3  →  >=0.0.3,<0.0.4
    ~1.2.3  →  >=1.2.3,<1.3.0
    ~1.2    →  >=1.2,<1.3
    *       →  (empty, no constraint)
    1.2.*   →  >=1.2,<1.3
    """
    spec = spec.strip()
    if not spec or spec == "*":
        return ""

    # Multiple constraints joined by "||" — take first (simplification)
    if "||" in spec:
        parts = [_poetry_version_to_pep440(p.strip()) for p in spec.split("||")]
        # For our "highest compatible" resolver, just return the widest constraint
        return parts[0] if parts else ""

    # Already PEP 440 compatible
    if re.match(r"^[><=!]", spec):
        return spec

    # Caret ^
    m = _CARET_RE.match(spec)
    if m:
        return _caret_to_pep440(m.group(1))

    # Tilde ~
    m = _TILDE_RE.match(spec)
    if m:
        return _tilde_to_pep440(m.group(1))

    # Wildcard 1.2.*
    if spec.endswith(".*"):
        base = spec[:-2]
        parts = base.split(".")
        upper_parts = parts[:-1] + [str(int(parts[-1]) + 1)]
        return f">={base}.0,<{'.'.join(upper_parts)}.0"

    # Bare version number — treat as ==
    return f"=={spec}"


def _caret_to_pep440(version: str) -> str:
    parts = version.split(".")
    nums = []
    for p in parts:
        try:
            nums.append(int(p))
        except ValueError:
            nums.append(0)

    # Find first non-zero
    first_nonzero = next((i for i, n in enumerate(nums) if n != 0), len(nums) - 1)
    upper = nums[: first_nonzero + 1]
    upper[-1] += 1
    upper_str = ".".join(str(n) for n in upper) + ".0" * (3 - len(upper))
    return f">={version},<{'.'.join(str(n) for n in upper)}"


def _tilde_to_pep440(version: str) -> str:
    parts = version.split(".")
    if len(parts) >= 2:
        upper = parts[:2]
        upper[-1] = str(int(upper[-1]) + 1)
        return f">={version},<{'.'.join(upper)}"
    else:
        return f">={version},<{str(int(parts[0]) + 1)}"


def _parse_pep508(dep_str: str) -> ParsedRequirement:
    try:
        req = Requirement(dep_str)
        return ParsedRequirement(
            name=_normalize_name(req.name),
            raw_name=req.name,
            specifier=str(req.specifier),
            extras=sorted(req.extras),
            marker=str(req.marker) if req.marker else None,
            raw_line=dep_str,
        )
    except InvalidRequirement as e:
        raise ValueError(f"Invalid PEP 508 dependency '{dep_str}': {e}") from e
