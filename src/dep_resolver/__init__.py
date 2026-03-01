"""dep-resolver — Python dependency resolver.

Public API with lazy imports so that `import dep_resolver` works
even without resolvelib or httpx installed.
"""

from __future__ import annotations

from typing import Any, Optional

__version__ = "1.0.0"

# Lightweight re-exports (models have no heavy deps)
from dep_resolver.models import (
    ParsedRequirement,
    ResolvedPackage,
    ResolutionResult,
    ResolverConfig,
    ConflictInfo,
)

__all__ = [
    "__version__",
    "resolve",
    "resolve_dependencies",
    "ResolverConfig",
    "ResolutionResult",
    "ParsedRequirement",
    "ResolvedPackage",
    "ConflictInfo",
]


def resolve_dependencies(
    requirements: list[ParsedRequirement],
    config: ResolverConfig,
    progress_callback: Any = None,
) -> ResolutionResult:
    """Resolve a list of parsed requirements. Lazy import wrapper."""
    from dep_resolver.resolver import resolve_dependencies as _r

    return _r(requirements, config, progress_callback=progress_callback)


def resolve(
    input_file: str | Any,
    *,
    python_version: Optional[str] = None,
    platform: Optional[str] = None,
    allow_prereleases: bool = False,
    index_url: str = "https://pypi.org",
    extra_index_urls: Optional[list[str]] = None,
    include_groups: Optional[list[str]] = None,
    update_inplace: bool = False,
) -> ResolutionResult:
    """High-level one-call API.

    >>> result = resolve("requirements.txt")
    >>> for pkg in result.resolved:
    ...     print(pkg.to_requirement_line())
    """
    from pathlib import Path

    from dep_resolver.parser import parse_requirements_txt, parse_pyproject_toml
    from dep_resolver.resolver import resolve_dependencies as _resolve

    path = Path(str(input_file))
    config = ResolverConfig(
        python_version=python_version,
        platform=platform,
        allow_prereleases=allow_prereleases,
        index_url=index_url,
        extra_index_urls=extra_index_urls or [],
        include_groups=include_groups or [],
        update_inplace=update_inplace,
    )

    if path.suffix == ".toml":
        requirements, requires_python = parse_pyproject_toml(
            path, include_groups=config.include_groups
        )
    else:
        requirements = parse_requirements_txt(path)

    result = _resolve(requirements, config)

    if update_inplace and path.suffix == ".toml":
        from dep_resolver.output.formatter import patch_pyproject_toml

        patch_pyproject_toml(path, result)

    return result
