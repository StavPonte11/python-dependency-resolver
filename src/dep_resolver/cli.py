"""
dep-resolver CLI

Usage:
  dep-resolver resolve requirements.txt
  dep-resolver resolve pyproject.toml --python 3.11 --format json
  dep-resolver resolve pyproject.toml --update-inplace
  dep-resolver resolve requirements.txt --index-url https://my.artifactory.com/simple
  dep-resolver cache clear
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import click

from dep_resolver.models import ResolverConfig, OutputFormat
from dep_resolver.output.formatter import (
    format_diff,
    format_json,
    format_requirements_txt,
    patch_pyproject_toml,
)


# ──────────────────────────────────────────────────────────────
# CLI group
# ──────────────────────────────────────────────────────────────

@click.group()
@click.version_option(package_name="dep-resolver")
def cli() -> None:
    """🔍 Python dependency resolver — finds the most advanced compatible versions."""


# ──────────────────────────────────────────────────────────────
# resolve command
# ──────────────────────────────────────────────────────────────

@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--format", "-f",
    type=click.Choice(["txt", "json", "diff"], case_sensitive=False),
    default="txt",
    show_default=True,
    help="Output format.",
)
@click.option(
    "--output", "-o",
    type=click.Path(path_type=Path),
    default=None,
    help="Write output to file instead of stdout.",
)
@click.option(
    "--python", "-p",
    default=None,
    metavar="VERSION",
    help="Target Python version e.g. '3.11'. Defaults to running interpreter.",
)
@click.option(
    "--platform",
    default=None,
    metavar="PLATFORM",
    help="Target platform: linux, darwin, win32.",
)
@click.option(
    "--pre",
    is_flag=True,
    default=False,
    help="Include pre-releases as candidates.",
)
@click.option(
    "--index-url",
    default="https://pypi.org",
    show_default=True,
    help="Primary package index URL (supports private Artifactory/devpi).",
)
@click.option(
    "--extra-index-url",
    multiple=True,
    metavar="URL",
    help="Extra package index URLs (can be repeated).",
)
@click.option(
    "--update-inplace",
    is_flag=True,
    default=False,
    help="Update the input pyproject.toml with resolved versions.",
)
@click.option(
    "--include-group",
    multiple=True,
    metavar="GROUP",
    help="Include Poetry group or optional-dep group (can be repeated).",
)
@click.option(
    "--no-transitive",
    is_flag=True,
    default=False,
    help="Only output direct dependencies.",
)
@click.option(
    "--cache-dir",
    default=None,
    type=click.Path(path_type=Path),
    help="Custom cache directory.",
)
@click.option(
    "--no-cache",
    is_flag=True,
    default=False,
    help="Disable disk cache (always fetch fresh).",
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    default=False,
    help="Show resolution progress.",
)
def resolve(
    input_file: Path,
    format: str,
    output: Optional[Path],
    python: Optional[str],
    platform: Optional[str],
    pre: bool,
    index_url: str,
    extra_index_url: tuple[str, ...],
    update_inplace: bool,
    include_group: tuple[str, ...],
    no_transitive: bool,
    cache_dir: Optional[Path],
    no_cache: bool,
    verbose: bool,
) -> None:
    """Resolve dependencies from INPUT_FILE to the most advanced compatible versions."""
    import logging

    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    # ── Parse ─────────────────────────────────────────────────
    click.echo(f"📖 Parsing {input_file.name}...", err=True)

    suffix = input_file.suffix.lower()
    name = input_file.name.lower()
    requirements = []
    requires_python_from_file: Optional[str] = None

    try:
        if name == "pyproject.toml" or suffix == ".toml":
            from dep_resolver.parser.pyproject_toml import parse_pyproject_toml
            requirements, requires_python_from_file = parse_pyproject_toml(
                input_file,
                include_groups=list(include_group) or None,
            )
        else:
            from dep_resolver.parser.requirements_txt import parse_requirements_txt
            requirements = parse_requirements_txt(input_file)
    except Exception as e:
        click.echo(f"❌ Parse error: {e}", err=True)
        sys.exit(1)

    if not requirements:
        click.echo("⚠️  No requirements found.", err=True)
        sys.exit(0)

    click.echo(f"   Found {len(requirements)} requirement(s).", err=True)

    # Determine Python version: CLI flag > file > running interpreter
    effective_python = python or requires_python_from_file
    if effective_python and effective_python.startswith(">="):
        # Extract minimum version from a specifier
        effective_python = effective_python.lstrip(">=<! ")

    # ── Configure ─────────────────────────────────────────────
    config = ResolverConfig(
        allow_prereleases=pre,
        python_version=effective_python,
        platform=platform,
        index_url=index_url.rstrip("/"),
        extra_index_urls=list(extra_index_url),
        cache_dir=Path("/dev/null") if no_cache else cache_dir,
        include_groups=list(include_group),
        update_inplace=update_inplace,
    )

    # ── Resolve ───────────────────────────────────────────────
    click.echo("⚙️  Resolving...", err=True)

    def progress(msg: str) -> None:
        if verbose:
            click.echo(f"   {msg}", err=True)

    from dep_resolver.resolver.provider import resolve_dependencies

    try:
        result = resolve_dependencies(requirements, config, progress_callback=progress if verbose else None)
    except Exception as e:
        click.echo(f"❌ Resolution error: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    # ── Report conflicts ──────────────────────────────────────
    if result.conflicts:
        click.echo("", err=True)
        click.echo("❌ Conflicts detected:", err=True)
        for c in result.conflicts:
            click.echo(f"   {c.message}", err=True)
        click.echo("", err=True)
        sys.exit(2)

    if result.warnings:
        for w in result.warnings:
            click.echo(f"⚠️  {w}", err=True)

    click.echo(
        f"✅ Resolved {len(result.resolved)} package(s).",
        err=True,
    )

    # ── Format output ─────────────────────────────────────────
    if format == "json":
        out = format_json(result)
    elif format == "diff":
        out = format_diff(requirements, result, color=sys.stdout.isatty())
    else:  # txt
        out = format_requirements_txt(
            result,
            include_transitive=not no_transitive,
        )

    # ── Update in-place ───────────────────────────────────────
    if update_inplace:
        if name != "pyproject.toml" and suffix != ".toml":
            click.echo("⚠️  --update-inplace only works with pyproject.toml files.", err=True)
        else:
            click.echo(f"📝 Updating {input_file} in-place...", err=True)
            patch_pyproject_toml(input_file, result)
            click.echo("✅ pyproject.toml updated.", err=True)

    # ── Write output ──────────────────────────────────────────
    if output:
        output.write_text(out, encoding="utf-8")
        click.echo(f"💾 Written to {output}", err=True)
    else:
        click.echo(out, nl=False)


# ──────────────────────────────────────────────────────────────
# cache subcommand
# ──────────────────────────────────────────────────────────────

@cli.group()
def cache() -> None:
    """Manage the local metadata cache."""


@cache.command("clear")
@click.option("--cache-dir", default=None, type=click.Path(path_type=Path))
def cache_clear(cache_dir: Optional[Path]) -> None:
    """Clear the local PyPI metadata cache."""
    from dep_resolver.resolver.pypi_client import PyPIClient, _default_cache_dir
    import shutil

    target = cache_dir or _default_cache_dir()
    pypi_cache = target / "pypi"
    if pypi_cache.exists():
        shutil.rmtree(pypi_cache)
        click.echo(f"✅ Cache cleared: {pypi_cache}")
    else:
        click.echo("ℹ️  No cache found.")


@cache.command("info")
@click.option("--cache-dir", default=None, type=click.Path(path_type=Path))
def cache_info(cache_dir: Optional[Path]) -> None:
    """Show cache statistics."""
    from dep_resolver.resolver.pypi_client import _default_cache_dir

    target = (cache_dir or _default_cache_dir()) / "pypi"
    if not target.exists():
        click.echo("ℹ️  No cache found.")
        return

    files = list(target.glob("*.json"))
    total_bytes = sum(f.stat().st_size for f in files)
    click.echo(f"Cache directory : {target}")
    click.echo(f"Cached entries  : {len(files)}")
    click.echo(f"Total size      : {total_bytes / 1024:.1f} KB")


# ──────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────

def main() -> None:
    cli()


if __name__ == "__main__":
    main()
