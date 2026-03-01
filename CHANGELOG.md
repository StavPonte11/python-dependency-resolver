# Changelog

All notable changes to **dep-resolver** are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] — 2024-01-15

### Added
- **Parser — `requirements.txt`**
  - Version specifiers (`>=`, `~=`, `!=`, `==`, `<`, `>`), extras, environment markers
  - Recursive `-r` includes with circular-reference guard
  - `-c` constraint files, `-e` editable installs
  - VCS/URL dependency passthrough (`git+`, `hg+`, …)
  - Duplicate entry merging (AND-combines specifiers)

- **Parser — `pyproject.toml`**
  - PEP 621 `[project]` format with `[project.optional-dependencies]`
  - Poetry `[tool.poetry.dependencies]` + `[tool.poetry.group.<name>.dependencies]`
  - Poetry version constraint conversion: `^`, `~`, `*`, `||`, `1.2.*`
  - Legacy `[tool.poetry.dev-dependencies]` support

- **Resolver**
  - Powered by `resolvelib` (same engine as modern pip)
  - Async PyPI JSON API with concurrent fetching (`httpx` + `asyncio`)
  - Highest-compatible-version-first selection strategy
  - Full backtracking with human-readable conflict messages
  - Environment marker evaluation (`sys_platform`, `python_version`, …)
  - `requires-python` enforcement per candidate
  - Yanked version filtering
  - Pre-release opt-in (`--pre`)
  - Private PyPI support (Artifactory, devpi, any PEP 503 index)
  - Persistent disk cache (JSON files, configurable TTL)

- **Output formats**
  - Pinned `requirements.txt` (direct + transitive sections, passthrough block)
  - Structured JSON (full metadata, suitable for tooling integration)
  - Colorized diff (original constraints → resolved pins)
  - In-place `pyproject.toml` patcher (text-based, preserves comments)

- **CLI** (`dep-resolver`)
  - `resolve` command with `--format`, `--output`, `--python`, `--platform`,
    `--pre`, `--index-url`, `--extra-index-url`, `--update-inplace`,
    `--include-group`, `--no-transitive`, `--verbose`
  - `cache info` and `cache clear` subcommands

- **MCP Server** (`dep-resolver-mcp`)
  - `resolve_dependencies` tool (file path or inline content)
  - `check_package_versions` tool
  - `explain_conflict` tool
  - `clear_cache` tool
  - stdio transport for Claude Desktop / AI assistants

- **PyCharm Integration (Level 1 — External Tool)**
  - Importable `DepResolver.xml` with 6 pre-built tool variants
  - `mcp_config.json` for MCP-capable IDEs

- **PyCharm Plugin (Level 3 — Kotlin)**
  - Right-click action on `requirements.txt` / `pyproject.toml`
  - Background task runner, resolution result dialog, conflict dialog
  - Settings panel (executable path, index URLs, Python version, groups, flags)
  - Persistent state via `PersistentStateComponent`
  - `Ctrl+Alt+Shift+R` default shortcut

- **Python package public API**
  - Top-level `resolve()` convenience function
  - Full re-export of `resolve_dependencies`, `ResolverConfig`, `ResolutionResult`,
    `ParsedRequirement`, `ResolvedPackage`
  - PEP 561 `py.typed` marker (typed package)

---

## [Unreleased]

### Planned
- `pip-compile`-style lockfile output
- Support for `uv` as an alternative resolver backend
- Watch mode (`--watch`) for automatic re-resolution on file change
- GitHub Actions workflow template for CI pinning
- JetBrains Marketplace publishing workflow
