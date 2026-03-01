# dep-resolver

**Python dependency resolver** that reads `requirements.txt` or `pyproject.toml` files and outputs the highest compatible pinned versions of every dependency, including all transitive dependencies.

[![Tests](https://github.com/your-org/dep-resolver/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/dep-resolver/actions)
[![PyPI version](https://badge.fury.io/py/dep-resolver.svg)](https://pypi.org/project/dep-resolver/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

## Features

- 📝 **Parse** `requirements.txt` (recursive `-r`, VCS/URL, extras, markers, continuation lines)
- 📦 **Parse** `pyproject.toml` (PEP 621 + Poetry, optional groups, multi-constraint)
- 🔍 **Resolve** transitive dependencies via PyPI JSON API
- 🎯 **Pin** to highest compatible versions
- 🔄 **Dual resolver** — resolvelib (primary) + stdlib fallback
- 📊 **Output** formats: txt, JSON, diff, in-place patching
- 🖥️ **CLI** tool with cache management
- 🤖 **MCP server** for AI assistant integration
- 🧩 **PyCharm integration** at three levels

## Quick Start

### Zero-install demo

```bash
# Clone and run — only needs Python 3.10+ and `packaging`
git clone https://github.com/your-org/dep-resolver.git
cd dep-resolver
pip install packaging
python demo.py
```

### Install from PyPI

```bash
pip install dep-resolver
```

### CLI Usage

```bash
# Resolve and show diff
dep-resolver resolve requirements.txt

# Generate lock file
dep-resolver resolve requirements.txt -f txt -o requirements.lock.txt

# JSON output
dep-resolver resolve pyproject.toml -f json

# Resolve with options
dep-resolver resolve pyproject.toml \
    --python 3.11 \
    --platform linux \
    --include-group dev \
    --include-group test

# Update pyproject.toml in-place
dep-resolver resolve pyproject.toml --update-inplace

# Pre-releases
dep-resolver resolve requirements.txt --pre

# Cache management
dep-resolver cache info
dep-resolver cache clear
```

### Python API

```python
import dep_resolver

# One-line API
result = dep_resolver.resolve("requirements.txt")
for pkg in result.resolved:
    print(pkg.to_requirement_line())

# With options
result = dep_resolver.resolve(
    "pyproject.toml",
    python_version="3.11",
    platform="linux",
    include_groups=["dev", "test"],
)

# Lower-level API
from dep_resolver import ResolverConfig, resolve_dependencies
from dep_resolver.parser import parse_requirements_txt

reqs = parse_requirements_txt("requirements.txt")
config = ResolverConfig(python_version="3.11", allow_prereleases=True)
result = resolve_dependencies(reqs, config)

if result.success:
    print(f"Resolved {len(result.resolved)} packages")
else:
    for conflict in result.conflicts:
        print(f"Conflict: {conflict.message}")
```

## Output Formats

### Diff (default)
```
Resolution diff (original → resolved):
==================================================
  + certifi==2024.6.2           (transitive)
  + charset-normalizer==3.3.2   (transitive)
  + idna==3.7                   (transitive)
  + urllib3==2.2.1               (transitive)
  requests: >=2.28 → ==2.32.3
  flask: >=2.0,<4.0 → ==3.0.3
```

### Requirements.txt lock file
```
# Direct dependencies
flask==3.0.3
requests==2.32.3

# Transitive dependencies
certifi==2024.6.2
charset-normalizer==3.3.2
```

### JSON
```json
{
  "success": true,
  "resolved": [
    {"name": "requests", "version": "2.32.3", "is_direct": true},
    {"name": "certifi", "version": "2024.6.2", "is_direct": false}
  ]
}
```

## PyCharm Integration

See [pycharm/PYCHARM_SETUP.md](pycharm/PYCHARM_SETUP.md) for full setup instructions.

| Level | Type | Use case |
|---|---|---|
| 1 | External Tool | Quick access from right-click menu |
| 2 | MCP Server | AI assistant integration |
| 3 | Kotlin Plugin | Native IDE integration with settings |

## Development

```bash
# Setup
git clone https://github.com/your-org/dep-resolver.git
cd dep-resolver
python -m venv venv && source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -e ".[dev]"

# Test
make test        # full pytest run
make test-fast   # no coverage
python demo.py   # zero-install runner

# Lint
make lint
make format
make typecheck
```

## Architecture

```
dep_resolver/
├── models.py              # Core dataclasses
├── parser/
│   ├── requirements_txt.py  # requirements.txt parser
│   └── pyproject_toml.py    # PEP 621 + Poetry parser
├── resolver/
│   ├── pypi_client.py       # httpx-based PyPI client
│   ├── pypi_client_stdlib.py # urllib fallback client
│   ├── pypi_client_mock.py  # 50+ package mock for tests
│   ├── provider.py          # resolvelib-based resolver
│   └── resolver_stdlib.py   # Greedy fallback resolver
├── output/
│   └── formatter.py         # txt/json/diff/patch formatters
├── cli.py                   # Click CLI
└── mcp_server.py            # MCP server (stdio)
```

## License

MIT — see [LICENSE](LICENSE).
