"""CLI entry point for dep-resolver using Click."""

from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

import click

from dep_resolver.models import ResolverConfig


@click.group()
@click.version_option(package_name="dep-resolver")
def main() -> None:
    """dep-resolver — Python dependency resolver."""


@main.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option("-f", "--format", "fmt", type=click.Choice(["txt", "json", "diff"]), default="diff")
@click.option("-o", "--output", "output_path", type=click.Path(path_type=Path), default=None)
@click.option("-p", "--python", "python_version", default=None)
@click.option("--platform", "target_platform", default=None)
@click.option("--pre", "allow_pre", is_flag=True, default=False)
@click.option("--index-url", default="https://pypi.org")
@click.option("--extra-index-url", multiple=True)
@click.option("--include-group", multiple=True)
@click.option("--update-inplace", is_flag=True, default=False)
@click.option("--no-transitive", is_flag=True, default=False)
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None)
@click.option("--no-cache", is_flag=True, default=False)
@click.option("-v", "--verbose", is_flag=True, default=False)
def resolve(
    input_file: Path,
    fmt: str,
    output_path: Path | None,
    python_version: str | None,
    target_platform: str | None,
    allow_pre: bool,
    index_url: str,
    extra_index_url: tuple[str, ...],
    include_group: tuple[str, ...],
    update_inplace: bool,
    no_transitive: bool,
    cache_dir: Path | None,
    no_cache: bool,
    verbose: bool,
) -> None:
    """Resolve dependencies from a requirements.txt or pyproject.toml file."""
    if verbose:
        logging.basicConfig(level=logging.DEBUG)

    config = ResolverConfig(
        python_version=python_version,
        platform=target_platform,
        allow_prereleases=allow_pre,
        index_url=index_url,
        extra_index_urls=list(extra_index_url),
        include_groups=list(include_group),
        update_inplace=update_inplace,
        cache_dir=cache_dir,
    )

    if no_cache:
        config.cache_dir = None

    # Parse input
    from dep_resolver.parser import parse_requirements_txt, parse_pyproject_toml

    requires_python = None
    if input_file.suffix == ".toml":
        requirements, requires_python = parse_pyproject_toml(
            input_file, include_groups=list(include_group)
        )
    else:
        requirements = parse_requirements_txt(input_file)

    if requires_python and not python_version:
        # Extract version hint from requires-python
        import re
        m = re.search(r"(\d+\.\d+)", requires_python)
        if m:
            config.python_version = m.group(1)

    # Resolve
    from dep_resolver.resolver import resolve_dependencies
    from dep_resolver.output.formatter import (
        format_requirements_txt,
        format_json,
        format_diff,
        patch_pyproject_toml,
    )

    def progress(msg: str) -> None:
        if verbose:
            click.echo(f"  {msg}", err=True)

    result = resolve_dependencies(requirements, config, progress_callback=progress)

    # Update in-place
    if update_inplace and input_file.suffix == ".toml":
        patch_pyproject_toml(input_file, result)
        click.echo(f"Updated {input_file} with pinned versions.")

    # Format output
    if fmt == "txt":
        output = format_requirements_txt(result, include_transitive=not no_transitive)
    elif fmt == "json":
        output = format_json(result)
    else:
        output = format_diff(requirements, result, color=output_path is None)

    if output_path:
        output_path.write_text(output, encoding="utf-8")
        click.echo(f"Written to {output_path}")
    else:
        click.echo(output, nl=False)

    # Exit code
    if not result.success:
        sys.exit(2)
    if result.warnings:
        for w in result.warnings:
            click.echo(f"Warning: {w}", err=True)


@main.group()
def cache() -> None:
    """Manage the dependency resolver cache."""


@cache.command("info")
def cache_info() -> None:
    """Show cache size and location."""
    config = ResolverConfig()
    cache_path = config.cache_dir
    if cache_path and cache_path.exists():
        total = sum(f.stat().st_size for f in cache_path.rglob("*") if f.is_file())
        click.echo(f"Cache directory: {cache_path}")
        click.echo(f"Cache size: {total / 1024:.1f} KB")
    else:
        click.echo(f"Cache directory: {cache_path} (empty or not created)")


@cache.command("clear")
def cache_clear() -> None:
    """Clear the disk cache."""
    config = ResolverConfig()
    cache_path = config.cache_dir
    if cache_path and cache_path.exists():
        total = sum(f.stat().st_size for f in cache_path.rglob("*") if f.is_file())
        shutil.rmtree(cache_path)
        click.echo(f"Cleared {total / 1024:.1f} KB from {cache_path}")
    else:
        click.echo("Cache is already empty.")
