# Contributing to dep-resolver

Thank you for considering contributing to dep-resolver!

## Development Setup

```bash
# Clone the repository
git clone https://github.com/your-org/dep-resolver.git
cd dep-resolver

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Install in development mode with all extras
pip install -e ".[dev]"

# Verify installation
dep-resolver --help
python -m pytest
```

## Project Layout

```
src/dep_resolver/
├── models.py              # Shared dataclasses (no dependencies)
├── parser/
│   ├── requirements_txt.py  # requirements.txt parser
│   └── pyproject_toml.py    # pyproject.toml parser (PEP 621 + Poetry)
├── resolver/
│   ├── __init__.py          # Auto-selects resolvelib or stdlib resolver
│   ├── provider.py          # resolvelib-based resolver
│   ├── resolver_stdlib.py   # stdlib fallback resolver
│   ├── pypi_client.py       # httpx-based PyPI client
│   ├── pypi_client_stdlib.py  # urllib fallback PyPI client
│   └── pypi_client_mock.py   # Offline mock for testing
├── output/
│   └── formatter.py        # txt, json, diff formatters + pyproject patcher
├── cli.py                  # Click CLI
└── mcp_server.py           # MCP stdio server
```

**Import order rule:** `models` ← `parser/*` ← `resolver/*` ← `output` ← `cli`. No circular imports.

## How to Add a New Parser

1. Create `src/dep_resolver/parser/your_format.py`
2. Implement a function returning `list[ParsedRequirement]`
3. Register it in `parser/__init__.py`
4. Add fixtures in `tests/fixtures/`
5. Add tests in `tests/test_your_format.py`

## How to Add a New Output Format

1. Add a `format_yourformat(result: ResolutionResult) -> str` function in `output/formatter.py`
2. Register the format name in `cli.py`'s `--format` option
3. Add tests in `tests/test_resolver.py`

## Running Tests

```bash
# Full test suite
make test

# Quick tests (no coverage)
make test-fast

# Linting
make lint

# Type checking
make typecheck

# Zero-install demo (no pytest needed)
python demo.py --tests
```

## Pull Request Process

1. Fork the repository and create a feature branch
2. Write tests for any new functionality
3. Ensure `make lint` and `make test` pass
4. Update CHANGELOG.md with your changes
5. Submit a PR with a clear description

## Release Process

```bash
# 1. Update version in pyproject.toml and src/dep_resolver/__init__.py
# 2. Update CHANGELOG.md
# 3. Commit and tag
git tag v1.x.x
git push origin v1.x.x

# 4. Build and publish (automated via CI on GitHub release)
make build
make release-test   # Upload to TestPyPI first
make release        # Upload to PyPI
```

## Code Style

- **Formatter:** ruff format (line length 100)
- **Linter:** ruff check with E, F, I, UP, B, SIM rules
- **Type checker:** mypy strict mode
- **Python:** 3.10+ (use `from __future__ import annotations` where needed)
