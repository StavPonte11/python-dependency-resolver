"""Resolver package — auto-selects resolvelib or stdlib fallback."""

from __future__ import annotations

from typing import Any

from dep_resolver.models import ParsedRequirement, ResolverConfig, ResolutionResult


def resolve_dependencies(
    requirements: list[ParsedRequirement],
    config: ResolverConfig,
    progress_callback: Any = None,
    _client_class: Any = None,
) -> ResolutionResult:
    """Resolve dependencies, auto-selecting the best available backend."""
    try:
        from dep_resolver.resolver.provider import resolve_dependencies as _r
    except ImportError:
        from dep_resolver.resolver.resolver_stdlib import resolve_dependencies as _r
    return _r(requirements, config, progress_callback=progress_callback,
              _client_class=_client_class)
