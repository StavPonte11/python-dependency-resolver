# PyCharm Setup Guide for dep-resolver

## Level 1: External Tool

### Installation

1. Install dep-resolver: `pip install dep-resolver`
2. Import the External Tools configuration:
   - **PyCharm** → **Settings** → **Tools** → **External Tools**
   - Click the gear icon → **Import** → select `pycharm/DepResolver.xml`
3. The tools appear under **Tools** → **External Tools** → **Dep Resolver**

### Usage

- Right-click any `requirements.txt` or `pyproject.toml` → **External Tools** → pick a variant
- Or: **Tools** menu → **External Tools** → **Dep Resolver**

### Available Tools

| Tool | Description |
|---|---|
| Resolve (Diff) | Show what would change |
| Resolve (txt) | Generate `requirements.lock.txt` |
| Resolve (JSON) | JSON output in console |
| Resolve + Update In-Place | Patch `pyproject.toml` with pins |
| Resolve (Pre-releases) | Include pre-release versions |
| Cache Clear | Clear the disk cache |

---

## Level 2: MCP Server (for AI assistants)

### Setup

1. Install with MCP support: `pip install "dep-resolver[mcp]"`
2. Add to your MCP configuration:

**Claude Desktop** (`claude_desktop_config.json`):
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "dep-resolver": {
      "command": "dep-resolver-mcp",
      "args": []
    }
  }
}
```

**PyCharm AI Assistant**: Copy `pycharm/mcp_config.json` to your project root.

### Available MCP Tools

- `resolve_dependencies` — Resolve a file or inline content
- `check_package_versions` — Query available versions
- `explain_conflict` — Get human-readable conflict explanation
- `clear_cache` — Clear the disk cache

---

## Level 3: Kotlin Plugin

### Building

```bash
cd plugin/
./gradlew buildPlugin
```

The plugin ZIP will be in `plugin/build/distributions/`.

### Installing

1. **PyCharm** → **Settings** → **Plugins** → gear icon → **Install Plugin from Disk...**
2. Select the ZIP file
3. Restart PyCharm

### Configuration

**Settings** → **Tools** → **Dep Resolver**:
- **Executable path**: Path to `dep-resolver` (default: searches PATH)
- **Index URL**: PyPI index URL
- **Python version**: Target Python version
- **Include groups**: Comma-separated group names

### Usage

- Right-click `requirements.txt` or `pyproject.toml` → **Resolve Dependencies**
- Or use keyboard shortcut: `Ctrl+Alt+Shift+R`
- Or: **Tools** menu → **Resolve Dependencies**

---

## Troubleshooting

**"dep-resolver not found"**
- Ensure it's installed in the active Python environment
- Set the full path in plugin settings (e.g., `/path/to/venv/bin/dep-resolver`)

**"No module named 'mcp'"**
- Install with: `pip install "dep-resolver[mcp]"`

**Plugin not visible in menus**
- Ensure the file is `requirements.txt` or `pyproject.toml`
- Check plugin is enabled in Settings → Plugins
