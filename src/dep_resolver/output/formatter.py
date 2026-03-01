"""Output formatters for resolution results.

Formats: requirements.txt, JSON, diff, and pyproject.toml patcher.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from dep_resolver.models import ParsedRequirement, ResolutionResult, ResolvedPackage


def format_requirements_txt(result: ResolutionResult, include_transitive: bool = True) -> str:
    """Format as a requirements.txt lock file."""
    lines: list[str] = []
    direct = [p for p in result.resolved if p.is_direct]
    transitive = [p for p in result.resolved if not p.is_direct]

    if direct:
        lines.append("# Direct dependencies")
        for pkg in sorted(direct, key=lambda p: p.name):
            lines.append(pkg.to_requirement_line())

    if include_transitive and transitive:
        lines.append("")
        lines.append("# Transitive dependencies")
        for pkg in sorted(transitive, key=lambda p: p.name):
            lines.append(pkg.to_requirement_line())

    if result.passthrough:
        lines.append("")
        lines.append("# VCS/URL (unchanged)")
        for p in result.passthrough:
            lines.append(p)

    return "\n".join(lines) + "\n"


def format_json(result: ResolutionResult) -> str:
    """Format as JSON."""
    data = {
        "success": result.success,
        "python_version": result.python_version,
        "platform": result.platform,
        "resolved": [
            {
                "name": pkg.name,
                "version": pkg.version,
                "is_direct": pkg.is_direct,
                "extras": pkg.extras,
                "marker": pkg.marker,
                "specifier_used": pkg.specifier_used,
                "source_group": pkg.source_group,
            }
            for pkg in result.resolved
        ],
        "passthrough": result.passthrough,
        "warnings": result.warnings,
        "conflicts": [
            {
                "package": c.package,
                "conflicting_constraints": c.conflicting_constraints,
                "message": c.message,
            }
            for c in result.conflicts
        ],
    }
    return json.dumps(data, indent=2) + "\n"


def format_diff(
    requirements: list[ParsedRequirement],
    result: ResolutionResult,
    color: bool = True,
) -> str:
    """Format as a diff showing original → resolved changes."""
    GREEN = "\033[32m" if color else ""
    YELLOW = "\033[33m" if color else ""
    RED = "\033[31m" if color else ""
    RESET = "\033[0m" if color else ""

    lines: list[str] = []
    lines.append("Resolution diff (original → resolved):")
    lines.append("=" * 50)

    direct_names = {r.name for r in requirements if not r.is_vcs and not r.is_url}
    resolved_map = {p.name: p for p in result.resolved}

    # Transitive (new) packages
    for pkg in sorted(result.resolved, key=lambda p: p.name):
        if not pkg.is_direct:
            lines.append(f"{GREEN}  + {pkg.name}=={pkg.version}           (transitive){RESET}")

    # Direct packages
    for req in sorted(requirements, key=lambda r: r.name):
        if req.is_vcs or req.is_url:
            continue
        if req.name in resolved_map:
            pkg = resolved_map[req.name]
            spec_display = req.specifier if req.specifier else "(any)"
            lines.append(f"  {req.name}: {spec_display} → =={pkg.version}")
        else:
            lines.append(f"{RED}  - {req.name}              (dropped/skipped){RESET}")

    if result.warnings:
        for w in result.warnings:
            lines.append(f"{YELLOW}  ! {w}{RESET}")

    return "\n".join(lines) + "\n"


def patch_pyproject_toml(path: Path, result: ResolutionResult) -> None:
    """Patch a pyproject.toml in-place, replacing version constraints with resolved pins.

    Uses regex-based text replacement to preserve comments and formatting.
    """
    content = path.read_text(encoding="utf-8")
    resolved_map = {p.name: p.version for p in result.resolved if p.is_direct}

    for pkg_name, version in resolved_map.items():
        # PEP 621 format: "package>=1.0" → "package==version"
        pattern = re.compile(
            r'("' + re.escape(pkg_name) + r')(\[.*?\])?((?:>=|<=|!=|~=|==|>|<)[^"]*?)(")',
            re.IGNORECASE,
        )
        replacement = rf'\1\2=={version}\4'
        content = pattern.sub(replacement, content)

        # Also try without specifier: "package" → "package==version"
        pattern2 = re.compile(
            r'("' + re.escape(pkg_name) + r'")',
            re.IGNORECASE,
        )

        # Poetry format: version = "^1.0" or package = "^1.0"
        pattern3 = re.compile(
            r'(' + re.escape(pkg_name) + r'\s*=\s*["\'])([^"\']*?)(["\'])',
            re.IGNORECASE,
        )
        content = pattern3.sub(rf'\g<1>=={version}\3', content)

        # Poetry table format: version = "^1.0"
        pattern4 = re.compile(
            r'(version\s*=\s*["\'])([^"\']*?)(["\'])',
        )
        # Only replace within the right context (after pkg_name)
        # This is best-effort for Poetry table forms

    path.write_text(content, encoding="utf-8")
