"""
Parser for requirements.txt files.

Handles:
- Version specifiers (>=, ~=, !=, ==, <, >)
- Extras (requests[security])
- Environment markers (; python_version >= "3.8")
- VCS deps (git+https://...)
- URL deps
- Editable installs (-e)
- Recursive includes (-r other.txt)
- Constraint files (-c constraints.txt)
- Inline comments
- Duplicate entries (merges constraints)
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from packaging.requirements import Requirement, InvalidRequirement

from dep_resolver.models import ParsedRequirement
from dep_resolver.parser.pyproject_toml import _poetry_version_to_pep440


_VCS_PREFIXES = ("git+", "hg+", "svn+", "bzr+")
_URL_RE = re.compile(r"^https?://|^ftp://")


def _normalize_name(name: str) -> str:
    """PEP 503 normalization: lowercase, replace [-_.] with -."""
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_requirements_txt(
    path: Path,
    *,
    _visited: Optional[set[Path]] = None,
) -> list[ParsedRequirement]:
    """
    Parse a requirements.txt file, recursively following -r includes.
    Returns a deduplicated, merged list of ParsedRequirement objects.
    """
    if _visited is None:
        _visited = set()

    path = path.resolve()
    if path in _visited:
        return []   # circular -r guard
    _visited.add(path)

    results: list[ParsedRequirement] = []

    lines = path.read_text(encoding="utf-8").splitlines()
    # Join continuation lines
    joined: list[str] = []
    buf = ""
    for line in lines:
        if line.endswith("\\"):
            buf += line[:-1]
        else:
            buf += line
            joined.append(buf)
            buf = ""
    if buf:
        joined.append(buf)

    for raw_line in joined:
        line = raw_line.strip()

        if not line:
            continue

        # Strip inline comments only for non-VCS lines.
        # VCS lines use #egg= and #subdirectory= fragments that look like comments.
        if not any(line.startswith(p) for p in _VCS_PREFIXES) and not line.lstrip('-e ').startswith(tuple(_VCS_PREFIXES)):
            line = _strip_comment(line)

        if not line:
            continue

        # -r / --requirement recursive include
        if line.startswith(("-r ", "--requirement ")):
            ref = line.split(None, 1)[1].strip()
            ref_path = path.parent / ref
            results.extend(parse_requirements_txt(ref_path, _visited=_visited))
            continue

        # -c / --constraint (we parse but mark as constraint)
        if line.startswith(("-c ", "--constraint ")):
            # constraints are informational for our resolver — include them
            ref = line.split(None, 1)[1].strip()
            ref_path = path.parent / ref
            results.extend(parse_requirements_txt(ref_path, _visited=_visited))
            continue

        # Editable install — must be checked BEFORE the generic '-' skip
        is_editable = False
        if line.startswith(("-e ", "--editable ")):
            is_editable = True
            line = line.split(None, 1)[1].strip()

        # Options we skip (index urls etc — handled via config)
        elif line.startswith("-"):
            continue

        # VCS dep
        if any(line.startswith(p) for p in _VCS_PREFIXES):
            results.append(ParsedRequirement(
                name=_extract_vcs_name(line),
                raw_name=line,
                specifier="",
                is_vcs=True,
                is_editable=is_editable,
                raw_line=raw_line.strip(),
            ))
            continue

        # URL dep
        if _URL_RE.match(line):
            results.append(ParsedRequirement(
                name=line,
                raw_name=line,
                specifier="",
                is_url=True,
                is_editable=is_editable,
                raw_line=raw_line.strip(),
            ))
            continue

        # Standard requirement
        try:
            req = Requirement(line)
            results.append(ParsedRequirement(
                name=_normalize_name(req.name),
                raw_name=req.name,
                specifier=str(req.specifier),
                extras=sorted(req.extras),
                marker=str(req.marker) if req.marker else None,
                is_editable=is_editable,
                raw_line=raw_line.strip(),
            ))
        except InvalidRequirement as e:
            raise ValueError(f"Could not parse requirement '{line}': {e}") from e

    return _merge_duplicates(results)


def _strip_comment(line: str) -> str:
    """Remove trailing # comment from a requirement line, respecting quoted strings."""
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i].strip()
    return line


def _extract_vcs_name(line: str) -> str:
    """Try to extract package name from VCS url egg fragment."""
    # git+https://github.com/org/repo.git#egg=mypackage
    if "#egg=" in line:
        return _normalize_name(line.split("#egg=", 1)[1].split("&")[0])
    # git+https://github.com/org/repo.git@tag#subdirectory=...
    # Fall back to repo name
    part = line.split("/")[-1].split(".git")[0].split("@")[0]
    return _normalize_name(part)


def _merge_duplicates(reqs: list[ParsedRequirement]) -> list[ParsedRequirement]:
    """
    Merge duplicate entries for the same package by AND-ing their specifiers.
    e.g. requests>=2.0  +  requests>=2.5  →  requests>=2.0,>=2.5
    """
    seen: dict[str, ParsedRequirement] = {}
    for req in reqs:
        if req.is_vcs or req.is_url:
            yield_key = f"_special_{req.raw_name}"
            seen[yield_key] = req
            continue
        key = req.name
        if key not in seen:
            seen[key] = req
        else:
            existing = seen[key]
            # Merge specifiers
            specs = set()
            if existing.specifier:
                specs.update(s.strip() for s in existing.specifier.split(",") if s.strip())
            if req.specifier:
                specs.update(s.strip() for s in req.specifier.split(",") if s.strip())
            existing.specifier = ",".join(sorted(specs))
            # Merge extras
            existing.extras = sorted(set(existing.extras) | set(req.extras))
    return list(seen.values())
