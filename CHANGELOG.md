# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2024-12-01

### Added
- **Parser: requirements.txt** — full PEP 508 parsing with extras, markers, VCS/URL deps, `-r`/`-c`/`-e` flags, continuation lines, duplicate merging, PEP 503 name normalization
- **Parser: pyproject.toml** — PEP 621 and Poetry format support with caret/tilde/wildcard version conversion, optional dependency groups, marker handling
- **Resolver: resolvelib-based** — `AbstractProvider` implementation selecting highest compatible versions with full marker evaluation and `requires-python` enforcement
- **Resolver: stdlib fallback** — greedy resolver with no third-party dependencies, 8-depth limit, conflict detection
- **PyPI client: httpx-based** — async client with dual-layer (memory + disk) caching, exponential backoff retry, concurrency semaphore, multi-index support
- **PyPI client: stdlib fallback** — `urllib.request`-based client with identical interface
- **PyPI client: mock** — offline mock with 50+ packages for tests and demos
- **Output formatters** — `txt` (requirements.lock), `json`, `diff` formats; `patch_pyproject_toml` for in-place updates (regex-based, comment-preserving)
- **CLI** — `dep-resolver resolve` and `dep-resolver cache` commands with full flag support
- **MCP server** — stdio transport with `resolve_dependencies`, `check_package_versions`, `explain_conflict`, `clear_cache` tools
- **Python API** — `resolve()` and `resolve_dependencies()` with lazy imports
- **PyCharm External Tool** — importable XML with 6 tool variants
- **PyCharm Kotlin plugin** — `ResolveAction` with background resolution, settings panel, keyboard shortcut
- **Demo runner** — `demo.py` zero-install test runner with pytest shims and 5 demo scenarios
- **Test suite** — 200+ tests across parser, resolver, and formatter modules
- **CI/CD** — GitHub Actions with Python 3.10–3.13 matrix, lint, test, build, OIDC publish
