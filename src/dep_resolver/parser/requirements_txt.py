"""Parser for requirements.txt files.

Handles PEP 508 requirements, VCS/URL deps, -r/-c/-e flags,
continuation lines, duplicate merging, and PEP 503 name normalization.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from packaging.requirements import Requirement

from dep_resolver.models import ParsedRequirement

_VCS_PREFIXES = ("git+", "hg+", "svn+", "bzr+")
_NORMALIZE_RE = re.compile(r"[-_.]+")


def _normalize_name(name: str) -> str:
    """Apply PEP 503 normalization: lowercase and collapse [-_.] runs to single hyphen."""
    return _NORMALIZE_RE.sub("-", name).lower()


def _strip_comment(line: str) -> str:
    """Strip inline comments (# ...) but respect quoted strings.

    This must NOT be called on VCS lines — #egg= fragments are not comments.
    """
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i].rstrip()
    return line.rstrip()


def _extract_vcs_name(line: str) -> str:
    """Extract package name from a VCS URL line.

    If #egg=name is present, use that. Otherwise extract repo slug from URL path.
    """
    egg_match = re.search(r"#egg=([^&\s]+)", line)
    if egg_match:
        return _normalize_name(egg_match.group(1))

    # Extract from URL path: strip scheme prefix, get last path component
    url = line
    for prefix in _VCS_PREFIXES:
        if url.startswith(prefix):
            url = url[len(prefix):]
            break

    # Remove fragment and query
    url = url.split("#")[0].split("?")[0]
    # Remove @branch suffix
    url = url.split("@")[0]
    # Get last path component
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    # Strip .git suffix
    if slug.endswith(".git"):
        slug = slug[:-4]
    return _normalize_name(slug)


def _is_vcs_line(line: str) -> bool:
    """Check if line is a VCS dependency (with or without -e prefix)."""
    stripped = line.strip()
    if stripped.startswith(("-e ", "--editable ")):
        rest = stripped.split(None, 1)[1] if " " in stripped else ""
        return any(rest.startswith(p) for p in _VCS_PREFIXES)
    return any(stripped.startswith(p) for p in _VCS_PREFIXES)


def _join_continuation_lines(lines: list[str]) -> list[str]:
    """Join backslash-continued lines before processing."""
    result: list[str] = []
    current = ""
    for line in lines:
        stripped = line.rstrip("\n\r")
        if stripped.endswith("\\"):
            current += stripped[:-1].strip() + " "
        else:
            current += stripped.strip()
            result.append(current)
            current = ""
    if current:
        result.append(current)
    return result


def parse_requirements_txt(
    path: Path,
    _visited: set[Path] | None = None,
) -> list[ParsedRequirement]:
    """Parse a requirements.txt file into a list of ParsedRequirements.

    Handles recursive includes (-r/-c), editable installs (-e),
    VCS/URL deps, continuation lines, and duplicate merging.
    """
    path = path.resolve()
    if _visited is None:
        _visited = set()

    if path in _visited:
        return []
    _visited.add(path)

    raw_lines = path.read_text(encoding="utf-8").splitlines()
    lines = _join_continuation_lines(raw_lines)

    # Collect by normalized name for duplicate merging
    seen: dict[str, ParsedRequirement] = {}
    result_order: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        # Determine if this is a VCS line BEFORE stripping comments
        is_vcs = _is_vcs_line(stripped)

        # Only strip comments for non-VCS lines (VCS lines have #egg=)
        if not is_vcs and not stripped.startswith(tuple(_VCS_PREFIXES)):
            stripped = _strip_comment(stripped)
            if not stripped:
                continue

        # Skip pure comment lines
        if stripped.startswith("#"):
            continue

        # -r / --requirement: recursive include
        if stripped.startswith(("-r ", "--requirement ")):
            ref_path = stripped.split(None, 1)[1].strip()
            ref_full = (path.parent / ref_path).resolve()
            sub_reqs = parse_requirements_txt(ref_full, _visited)
            for req in sub_reqs:
                _merge_requirement(req, seen, result_order)
            continue

        # -c / --constraint: treat as requirements
        if stripped.startswith(("-c ", "--constraint ")):
            ref_path = stripped.split(None, 1)[1].strip()
            ref_full = (path.parent / ref_path).resolve()
            sub_reqs = parse_requirements_txt(ref_full, _visited)
            for req in sub_reqs:
                _merge_requirement(req, seen, result_order)
            continue

        # -e / --editable: strip prefix, continue processing
        is_editable = False
        if stripped.startswith(("-e ", "--editable ")):
            is_editable = True
            stripped = stripped.split(None, 1)[1].strip()

        # Other flags (must be AFTER editable check)
        if stripped.startswith("-"):
            continue

        # VCS deps
        if any(stripped.startswith(p) for p in _VCS_PREFIXES):
            name = _extract_vcs_name(stripped)
            raw_name = name  # VCS names come from #egg= or slug
            # Check for #egg= to get raw_name casing
            egg_match = re.search(r"#egg=([^&\s]+)", stripped)
            if egg_match:
                raw_name = egg_match.group(1)
            req = ParsedRequirement(
                name=name,
                raw_name=raw_name,
                specifier="",
                extras=[],
                marker=None,
                is_vcs=True,
                is_url=False,
                is_editable=is_editable,
                raw_line=line.strip(),
            )
            _merge_requirement(req, seen, result_order)
            continue

        # URL deps
        if stripped.startswith(("http://", "https://")):
            # Try to extract name from #egg= or from URL
            egg_match = re.search(r"#egg=([^&\s]+)", stripped)
            if egg_match:
                raw_name = egg_match.group(1)
                name = _normalize_name(raw_name)
            else:
                slug = stripped.rstrip("/").rsplit("/", 1)[-1]
                slug = slug.split("#")[0].split("?")[0]
                if slug.endswith((".tar.gz", ".zip", ".whl")):
                    slug = slug.rsplit(".", 1)[0]
                    if slug.endswith(".tar"):
                        slug = slug[:-4]
                raw_name = slug
                name = _normalize_name(slug)
            req = ParsedRequirement(
                name=name,
                raw_name=raw_name,
                specifier="",
                extras=[],
                marker=None,
                is_vcs=False,
                is_url=True,
                is_editable=is_editable,
                raw_line=line.strip(),
            )
            _merge_requirement(req, seen, result_order)
            continue

        # Normal PEP 508 requirement
        try:
            parsed = Requirement(stripped)
        except Exception:
            # Skip unparseable lines
            continue

        name = _normalize_name(parsed.name)
        req = ParsedRequirement(
            name=name,
            raw_name=parsed.name,
            specifier=str(parsed.specifier),
            extras=sorted(parsed.extras),
            marker=str(parsed.marker) if parsed.marker else None,
            is_vcs=False,
            is_url=False,
            is_editable=is_editable,
            raw_line=line.strip(),
        )
        _merge_requirement(req, seen, result_order)

    return [seen[k] for k in result_order]


def _merge_requirement(
    req: ParsedRequirement,
    seen: dict[str, ParsedRequirement],
    order: list[str],
) -> None:
    """Merge a requirement into the seen dict, combining specifiers and extras."""
    key = req.name
    if key not in seen:
        seen[key] = req
        order.append(key)
    else:
        existing = seen[key]
        # VCS/URL deps: keep first occurrence
        if req.is_vcs or req.is_url:
            return
        if existing.is_vcs or existing.is_url:
            return

        # Merge specifiers: AND them together
        if req.specifier:
            if existing.specifier:
                existing.specifier = f"{existing.specifier},{req.specifier}"
            else:
                existing.specifier = req.specifier

        # Merge extras: union
        merged_extras = sorted(set(existing.extras) | set(req.extras))
        existing.extras = merged_extras

        # Keep marker from first if both have one
        if req.marker and not existing.marker:
            existing.marker = req.marker

        # Keep editable flag
        if req.is_editable:
            existing.is_editable = True
