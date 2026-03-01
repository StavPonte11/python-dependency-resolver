"""Parser for pyproject.toml files.

Supports both PEP 621 ([project]) and Poetry ([tool.poetry]) formats.
Converts Poetry version constraints to PEP 440.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Optional

from packaging.requirements import Requirement

from dep_resolver.models import ParsedRequirement

if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]

_NORMALIZE_RE = re.compile(r"[-_.]+")


def _normalize_name(name: str) -> str:
    """Apply PEP 503 normalization."""
    return _NORMALIZE_RE.sub("-", name).lower()


def _poetry_version_to_pep440(version: str) -> str:
    """Convert a Poetry version constraint to PEP 440.

    Handles caret (^), tilde (~), wildcard (*), bare versions,
    empty strings, and || (OR) constraints.
    """
    version = version.strip()
    if not version:
        return ""

    # Handle OR constraints: take first branch only
    if "||" in version:
        version = version.split("||")[0].strip()

    # Caret constraint: ^X.Y.Z
    if version.startswith("^"):
        v = version[1:].strip()
        parts = v.split(".")
        int_parts = [int(p) for p in parts]

        # Find leftmost non-zero component
        if int_parts[0] != 0:
            # Increment major
            upper = str(int_parts[0] + 1)
        elif len(int_parts) >= 2 and int_parts[1] != 0:
            # Increment minor
            upper = f"0.{int_parts[1] + 1}"
        elif len(int_parts) >= 3:
            # Increment patch
            upper = f"0.0.{int_parts[2] + 1}"
        else:
            upper = str(int_parts[0] + 1)

        return f">={v},<{upper}"

    # Tilde constraint: ~X.Y.Z or ~X.Y
    if version.startswith("~") and not version.startswith("~="):
        v = version[1:].strip()
        parts = v.split(".")
        int_parts = [int(p) for p in parts]

        # Always bump minor
        if len(int_parts) >= 2:
            upper = f"{int_parts[0]}.{int_parts[1] + 1}"
        else:
            upper = f"{int_parts[0] + 1}"

        return f">={v},<{upper}"

    # Pure wildcard: *
    if version == "*":
        return ""

    # Partial wildcard: X.Y.* or X.*
    if version.endswith(".*"):
        base = version[:-2]
        parts = base.split(".")
        int_parts = [int(p) for p in parts]

        if len(int_parts) == 1:
            # X.* → >=X.0,<X+1.0
            return f">={int_parts[0]}.0,<{int_parts[0] + 1}.0"
        elif len(int_parts) == 2:
            # X.Y.* → >=X.Y.0,<X.Y+1.0
            return f">={int_parts[0]}.{int_parts[1]}.0,<{int_parts[0]}.{int_parts[1] + 1}.0"
        return ""

    # PEP 440 passthrough: starts with operator
    if version.startswith((">=", "<=", "!=", "==", "~=", ">", "<")):
        return version

    # Bare version: X.Y.Z → ==X.Y.Z
    if re.match(r"^\d+(\.\d+)*$", version):
        return f"=={version}"

    return version


def _poetry_python_to_marker(python_constraint: str) -> str:
    """Convert a Poetry python constraint like '^3.8' or '<3.11' to a PEP 508 marker."""
    constraint = python_constraint.strip()

    # If it starts with an operator, use it directly
    if constraint.startswith((">=", "<=", "!=", "==", "~=", ">", "<")):
        # Extract operator and version
        match = re.match(r"([><=!~]+)\s*(.+)", constraint)
        if match:
            op, ver = match.group(1), match.group(2).strip()
            # Use python_version with major.minor
            parts = ver.split(".")
            if len(parts) >= 2:
                short_ver = f"{parts[0]}.{parts[1]}"
            else:
                short_ver = ver
            return f'python_version {op} "{short_ver}"'

    # Caret/tilde: convert, then generate marker
    pep440 = _poetry_version_to_pep440(constraint)
    if pep440:
        # Parse the compound specifier into markers
        specs = pep440.split(",")
        markers = []
        for spec in specs:
            spec = spec.strip()
            match = re.match(r"([><=!~]+)\s*(.+)", spec)
            if match:
                op, ver = match.group(1), match.group(2).strip()
                parts = ver.split(".")
                if len(parts) >= 2:
                    short_ver = f"{parts[0]}.{parts[1]}"
                else:
                    short_ver = ver
                markers.append(f'python_version {op} "{short_ver}"')
        return " and ".join(markers)

    return ""


def parse_pyproject_toml(
    path: Path,
    include_groups: list[str] | None = None,
) -> tuple[list[ParsedRequirement], str | None]:
    """Parse a pyproject.toml file.

    Returns (requirements, requires_python_string).
    Supports PEP 621 ([project]) and Poetry ([tool.poetry]) formats.
    Raises ValueError if neither format is found.
    """
    path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    content = path.read_bytes()
    try:
        data = tomllib.loads(content.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Malformed TOML: {exc}") from exc

    include_groups = include_groups or []

    project = data.get("project")
    poetry = data.get("tool", {}).get("poetry")

    if project is not None:
        return _parse_pep621(data, include_groups)
    elif poetry is not None:
        return _parse_poetry(data, include_groups)
    else:
        raise ValueError(
            "pyproject.toml has neither [project] nor [tool.poetry] section"
        )


def _parse_pep621(
    data: dict,
    include_groups: list[str],
) -> tuple[list[ParsedRequirement], str | None]:
    """Parse PEP 621 format pyproject.toml."""
    project = data.get("project", {})
    requires_python = project.get("requires-python")

    requirements: list[ParsedRequirement] = []

    # Core dependencies
    deps = project.get("dependencies", [])
    for dep_str in deps:
        req = _parse_pep508_dep(dep_str)
        if req:
            requirements.append(req)

    # Optional dependency groups
    opt_deps = project.get("optional-dependencies", {})
    for group_name, group_deps in opt_deps.items():
        if group_name in include_groups:
            for dep_str in group_deps:
                req = _parse_pep508_dep(dep_str, source_group=group_name)
                if req:
                    requirements.append(req)

    return requirements, requires_python


def _parse_pep508_dep(
    dep_str: str,
    source_group: Optional[str] = None,
) -> Optional[ParsedRequirement]:
    """Parse a single PEP 508 dependency string."""
    try:
        parsed = Requirement(dep_str)
    except Exception:
        return None

    name = _normalize_name(parsed.name)
    return ParsedRequirement(
        name=name,
        raw_name=parsed.name,
        specifier=str(parsed.specifier),
        extras=sorted(parsed.extras),
        marker=str(parsed.marker) if parsed.marker else None,
        source_group=source_group,
        raw_line=dep_str,
    )


def _parse_poetry(
    data: dict,
    include_groups: list[str],
) -> tuple[list[ParsedRequirement], str | None]:
    """Parse Poetry format pyproject.toml."""
    poetry = data.get("tool", {}).get("poetry", {})
    requirements: list[ParsedRequirement] = []
    requires_python: str | None = None

    # Main dependencies
    main_deps = poetry.get("dependencies", {})
    for pkg_name, value in main_deps.items():
        # Skip the python key — it defines runtime, not a dependency
        if pkg_name.lower() == "python":
            if isinstance(value, str):
                pep440 = _poetry_version_to_pep440(value)
                if pep440:
                    requires_python = pep440
            continue

        req = _parse_poetry_dep(pkg_name, value)
        if req:
            requirements.append(req)

    # New-style groups: [tool.poetry.group.<name>.dependencies]
    groups = poetry.get("group", {})
    for group_name, group_data in groups.items():
        if group_name in include_groups:
            group_deps = group_data.get("dependencies", {})
            for pkg_name, value in group_deps.items():
                req = _parse_poetry_dep(pkg_name, value, source_group=group_name)
                if req:
                    requirements.append(req)

    # Legacy dev-dependencies: [tool.poetry.dev-dependencies]
    if "dev" in include_groups:
        dev_deps = poetry.get("dev-dependencies", {})
        for pkg_name, value in dev_deps.items():
            req = _parse_poetry_dep(pkg_name, value, source_group="dev")
            if req:
                requirements.append(req)

    return requirements, requires_python


def _parse_poetry_dep(
    pkg_name: str,
    value: str | dict | list,
    source_group: Optional[str] = None,
) -> Optional[ParsedRequirement]:
    """Parse a single Poetry dependency entry."""
    name = _normalize_name(pkg_name)

    # String value: simple version constraint
    if isinstance(value, str):
        specifier = _poetry_version_to_pep440(value)
        return ParsedRequirement(
            name=name,
            raw_name=pkg_name,
            specifier=specifier,
            extras=[],
            marker=None,
            source_group=source_group,
            raw_line=f"{pkg_name} = \"{value}\"",
        )

    # Array of tables: take first entry
    if isinstance(value, list):
        if len(value) > 0:
            first = value[0]
            return _parse_poetry_dep(pkg_name, first, source_group)
        return None

    # Table value
    if isinstance(value, dict):
        # VCS/path/URL deps → passthrough
        if "git" in value:
            return ParsedRequirement(
                name=name,
                raw_name=pkg_name,
                specifier="",
                extras=value.get("extras", []),
                marker=None,
                is_vcs=True,
                source_group=source_group,
                raw_line=f"{pkg_name} = {{git = \"{value['git']}\"}}",
            )
        if "path" in value or "url" in value:
            return ParsedRequirement(
                name=name,
                raw_name=pkg_name,
                specifier="",
                extras=value.get("extras", []),
                marker=None,
                is_url=True,
                source_group=source_group,
                raw_line=f"{pkg_name} = {value}",
            )

        version_str = value.get("version", "")
        specifier = _poetry_version_to_pep440(version_str) if version_str else ""
        extras = sorted(value.get("extras", []))

        # Build marker from python or markers key
        marker = None
        if "markers" in value:
            marker = value["markers"]
        elif "python" in value:
            marker = _poetry_python_to_marker(value["python"])

        return ParsedRequirement(
            name=name,
            raw_name=pkg_name,
            specifier=specifier,
            extras=extras,
            marker=marker,
            source_group=source_group,
            raw_line=f"{pkg_name} = {value}",
        )

    return None
