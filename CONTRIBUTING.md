# Contributing to dep-resolver

Thank you for taking the time to contribute!

---

## Development setup

```bash
# 1. Clone
git clone https://github.com/your-org/dep-resolver
cd dep-resolver

# 2. Create a virtual environment (Python 3.10+)
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install in editable mode with all dev extras
pip install -e ".[dev,mcp]"

# 4. Verify tests pass
pytest
```

## Running the test suite

```bash
# All tests with coverage
pytest

# Fast (no coverage)
pytest --no-cov

# Single file
pytest tests/test_parser.py -v

# With live PyPI (integration tests, needs network)
pytest tests/test_integration.py -v --live
```

## Code style

This project uses **ruff** for linting + formatting and **mypy** for type checking.

```bash
# Lint
ruff check src/ tests/

# Format
ruff format src/ tests/

# Type check
mypy src/dep_resolver
```

Or run everything at once:
```bash
make lint
```

## Project layout

```
src/dep_resolver/
├── __init__.py          ← public API + resolve() convenience fn
├── models.py            ← dataclasses (ParsedRequirement, ResolvedPackage, …)
├── cli.py               ← click CLI
├── mcp_server.py        ← MCP stdio server
├── parser/
│   ├── requirements_txt.py
│   └── pyproject_toml.py
├── resolver/
│   ├── provider.py      ← resolvelib AbstractProvider
│   └── pypi_client.py   ← async PyPI API client + cache
└── output/
    └── formatter.py     ← txt / JSON / diff / pyproject patch
```

## Adding a new output format

1. Add a new `format_*` function in `src/dep_resolver/output/formatter.py`
2. Add the format name to the `OutputFormat` enum in `models.py`
3. Wire it up in `cli.py` under the `resolve` command's `--format` option
4. Add a test in `tests/test_resolver.py` under `TestOutputFormatters`

## Adding a new parser

1. Create `src/dep_resolver/parser/your_format.py`
2. Return `list[ParsedRequirement]` (and optionally `requires_python`)
3. Register it in `parser/__init__.py`
4. Add format detection in `cli.py` and `__init__.py → resolve()`
5. Add tests in `tests/test_parser.py`

## Submitting a pull request

1. Fork the repo and create a branch: `git checkout -b feat/my-feature`
2. Make your changes and add tests
3. Ensure `pytest` and `ruff check` pass with no errors
4. Open a PR against `main` with a clear description

## Versioning

We follow [Semantic Versioning](https://semver.org/).  
Bump the version in **one place**: `src/dep_resolver/__init__.py` (`__version__`).  
`pyproject.toml` reads from there via the `version` field.

## Releasing to PyPI

```bash
# Build
make build

# Check the dist
twine check dist/*

# Upload to TestPyPI first
twine upload --repository testpypi dist/*

# Upload to PyPI
twine upload dist/*
```

Or use the Makefile:
```bash
make release
```
