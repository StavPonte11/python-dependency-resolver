"""Data models for dep-resolver.

All dataclasses are defined here. Every other module imports from this one —
no circular imports.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ParsedRequirement:
    """A single parsed requirement from requirements.txt or pyproject.toml."""

    name: str  # Normalized (PEP 503): lowercase, [-_.] → -
    raw_name: str  # Original casing as written
    specifier: str  # e.g. ">=2.0,<3.0"
    extras: list[str]  # e.g. ["redis", "sqs"]
    marker: Optional[str]  # e.g. "python_version < '3.11'"
    is_vcs: bool = False
    is_url: bool = False
    is_editable: bool = False
    source_group: Optional[str] = None  # "dev", "test", etc.
    raw_line: Optional[str] = None  # Original unparsed line


@dataclass
class ResolvedPackage:
    """A resolved package with a pinned version."""

    name: str
    version: str
    specifier_used: str
    extras: list[str]
    marker: Optional[str]
    is_direct: bool
    source_group: Optional[str] = None
    homepage: Optional[str] = None
    summary: Optional[str] = None

    def to_requirement_line(self) -> str:
        """Format as a pip-installable requirement line."""
        extras = f"[{','.join(self.extras)}]" if self.extras else ""
        marker = f" ; {self.marker}" if self.marker else ""
        return f"{self.name}{extras}=={self.version}{marker}"


@dataclass
class ConflictInfo:
    """Information about a resolution conflict."""

    package: str
    conflicting_constraints: list[tuple[str, str]]  # [(requirer, specifier), ...]
    message: str


@dataclass
class ResolutionResult:
    """The complete result of a dependency resolution."""

    resolved: list[ResolvedPackage]
    conflicts: list[ConflictInfo]
    warnings: list[str]
    passthrough: list[str]  # VCS/URL lines returned unchanged
    python_version: Optional[str] = None
    platform: Optional[str] = None

    @property
    def success(self) -> bool:
        """True if resolution completed with no conflicts."""
        return len(self.conflicts) == 0


def _default_cache_dir() -> Optional[Path]:
    """Return the platform-appropriate default cache directory."""
    if sys.platform == "win32":
        local = Path.home() / "AppData" / "Local" / "dep-resolver"
    else:
        local = Path.home() / ".cache" / "dep-resolver"
    return local


@dataclass
class ResolverConfig:
    """Configuration for the dependency resolver."""

    python_version: Optional[str] = None
    platform: Optional[str] = None  # "linux", "darwin", "win32"
    allow_prereleases: bool = False
    index_url: str = "https://pypi.org"
    extra_index_urls: list[str] = field(default_factory=list)
    include_groups: list[str] = field(default_factory=list)
    update_inplace: bool = False
    cache_dir: Optional[Path] = field(default=None)
    cache_ttl_versions: int = 3600
    cache_ttl_metadata: int = 86400
    request_timeout: int = 15
    max_concurrent_requests: int = 10

    def __post_init__(self) -> None:
        if self.cache_dir is None:
            self.cache_dir = _default_cache_dir()
