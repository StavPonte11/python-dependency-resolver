"""
Core data models for the dependency resolver.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class InputFormat(Enum):
    REQUIREMENTS_TXT = "requirements.txt"
    PYPROJECT_TOML = "pyproject.toml"


class OutputFormat(Enum):
    REQUIREMENTS_TXT = "requirements_txt"
    JSON = "json"
    DIFF = "diff"
    PYPROJECT_PATCH = "pyproject_patch"


@dataclass
class ParsedRequirement:
    """A single parsed dependency from any input format."""
    name: str                              # normalized (lowercase, hyphens)
    raw_name: str                          # as written in source
    specifier: str                         # e.g. ">=2.0,<3.0"
    extras: list[str] = field(default_factory=list)
    marker: Optional[str] = None           # e.g. 'python_version >= "3.8"'
    is_vcs: bool = False
    is_url: bool = False
    is_editable: bool = False
    raw_line: str = ""                     # original line for passthrough
    source_group: Optional[str] = None    # poetry group, optional-dep group, etc.

    def __repr__(self) -> str:
        extras_str = f"[{','.join(self.extras)}]" if self.extras else ""
        marker_str = f" ; {self.marker}" if self.marker else ""
        return f"{self.raw_name}{extras_str}{self.specifier}{marker_str}"


@dataclass
class ResolvedPackage:
    """A fully resolved package with pinned version."""
    name: str
    version: str
    specifier_used: str                    # original constraint that was satisfied
    extras: list[str] = field(default_factory=list)
    marker: Optional[str] = None
    dependencies: list[str] = field(default_factory=list)   # transitive dep names
    is_direct: bool = True
    yanked: bool = False
    is_prerelease: bool = False
    source_group: Optional[str] = None

    def to_requirement_line(self) -> str:
        extras_str = f"[{','.join(self.extras)}]" if self.extras else ""
        marker_str = f" ; {self.marker}" if self.marker else ""
        return f"{self.name}{extras_str}=={self.version}{marker_str}"


@dataclass
class ConflictInfo:
    """Describes an unresolvable conflict between packages."""
    package: str
    conflicting_constraints: list[tuple[str, str]]   # [(requirer, constraint), ...]
    message: str


@dataclass
class ResolutionResult:
    """Full result of a resolution run."""
    resolved: list[ResolvedPackage]
    conflicts: list[ConflictInfo]
    warnings: list[str]
    passthrough: list[str]    # VCS/URL lines passed through unchanged
    python_version: Optional[str] = None
    platform: Optional[str] = None

    @property
    def success(self) -> bool:
        return len(self.conflicts) == 0


@dataclass
class ResolverConfig:
    """Runtime configuration for the resolver."""
    allow_prereleases: bool = False
    python_version: Optional[str] = None       # e.g. "3.11"
    platform: Optional[str] = None             # e.g. "linux", "win32", "darwin"
    index_url: str = "https://pypi.org"        # supports private PyPI
    extra_index_urls: list[str] = field(default_factory=list)
    cache_dir: Optional[str] = None            # None = ~/.cache/dep-resolver
    cache_ttl_versions: int = 3600             # seconds for version list cache
    cache_ttl_metadata: int = 86400            # seconds for specific version metadata
    max_concurrent_requests: int = 10
    request_timeout: int = 15
    include_groups: list[str] = field(default_factory=list)  # poetry groups to include
    update_inplace: bool = False               # patch pyproject.toml in place
