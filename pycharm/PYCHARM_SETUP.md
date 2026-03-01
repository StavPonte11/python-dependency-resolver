# PyCharm Integration Guide — dep-resolver

This guide covers all three integration levels.

---

## Prerequisites

Install dep-resolver (choose one):

```bash
# Via pipx (recommended — isolated, available globally)
pipx install dep-resolver

# Via pip
pip install dep-resolver

# From source
cd dep-resolver
pip install -e ".[mcp]"
```

Verify installation:
```bash
dep-resolver --version
```

---

## Level 1 — External Tool (Zero Plugin Code)

Fastest way to get started. No plugin installation needed.

### Option A: Import the XML config

1. Copy `pycharm/DepResolver.xml` to:
   - **macOS/Linux**: `~/.config/JetBrains/PyCharm<version>/tools/`
   - **Windows**: `%APPDATA%\JetBrains\PyCharm<version>\tools\`
2. Restart PyCharm
3. Open any `requirements.txt` or `pyproject.toml`
4. Right-click in editor → **External Tools → DepResolver → Resolve (JSON)**

### Option B: Manual setup

Go to **Settings → Tools → External Tools → +**

| Field | Value |
|-------|-------|
| Name | Resolve Dependencies |
| Program | `dep-resolver` |
| Arguments | `resolve $FilePath$ --format diff` |
| Working directory | `$ProjectFileDir$` |

Tick **Open console for tool output**.

### Setting keyboard shortcuts

**Settings → Keymap → External Tools → DepResolver → Resolve (JSON)** → double-click → Add Keyboard Shortcut.

Suggested: `Ctrl+Alt+Shift+R` (Cmd+Alt+Shift+R on Mac).

### Available External Tool variants

| Tool Name | What it does |
|-----------|-------------|
| Resolve (JSON) | Full resolution with metadata, shown in Run window |
| Resolve → requirements.txt | Saves pinned `requirements.pinned.txt` next to input |
| Resolve (Diff) | Shows what changed from original to resolved |
| Resolve + Update pyproject.toml | Patches pyproject.toml in-place |
| Resolve (include pre-releases) | Includes alpha/beta/rc candidates |
| Clear dep-resolver cache | Wipes the local PyPI metadata cache |

---

## Level 2 — MCP Server (Claude AI Integration)

This makes dep-resolver available as a tool when you use Claude in PyCharm or Claude Desktop.

### Install with MCP support

```bash
pipx install "dep-resolver[mcp]"
# or
pip install "dep-resolver[mcp]"
```

### Configure Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS)
or `%APPDATA%\Claude\claude_desktop_config.json` (Windows):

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

Restart Claude Desktop. You can now say:
- *"Resolve the dependencies in /path/to/pyproject.toml"*
- *"What versions of requests are available?"*
- *"Why do flask and werkzeug conflict in my requirements.txt?"*

### Configure PyCharm MCP (if your IDE version supports it)

Copy `pycharm/mcp_config.json` and follow your IDE's MCP configuration docs.

### Available MCP tools

| Tool | Description |
|------|-------------|
| `resolve_dependencies` | Full resolution from file path or inline content |
| `check_package_versions` | List available versions for any package |
| `explain_conflict` | Diagnose why a set of constraints conflicts |
| `clear_cache` | Clear the local PyPI metadata cache |

---

## Level 3 — PyCharm Plugin (Most Integrated)

Full IDE integration with diff view, settings panel, and automatic file watching.

### Build the plugin

Requirements: JDK 17+, Gradle

```bash
cd plugin
./gradlew buildPlugin
# Output: plugin/build/distributions/dep-resolver-plugin-1.0.0.zip
```

### Install in PyCharm

**Settings → Plugins → gear icon → Install Plugin from Disk** → select the `.zip`

Or install from JetBrains Marketplace (once published):
**Settings → Plugins → Marketplace → search "Dep Resolver"**

### Configure the plugin

**Settings → Tools → Dep Resolver**

| Setting | Description |
|---------|-------------|
| Resolver executable | Path to `dep-resolver` binary |
| Primary index URL | PyPI or private Artifactory/devpi URL |
| Extra index URLs | Space-separated additional index URLs |
| Target Python version | e.g. `3.11`; blank = auto-detect from project |
| Include groups | Comma-separated Poetry/optional-dep groups |
| Allow pre-releases | Include alpha/beta/rc versions |
| Update pyproject.toml in-place | Auto-patch after resolution |
| Show diff after resolution | Open result dialog |

### Using the plugin

1. **Right-click** any `requirements.txt` or `pyproject.toml` in the Project panel
2. Select **Resolve Dependencies**
3. A background task runs the resolver
4. Results appear in a diff panel showing original constraints → pinned versions
5. Conflicts are shown in a red dialog with explanations

### Keyboard shortcut

`Ctrl+Alt+Shift+R` (configurable via Settings → Keymap → Plug-ins → DepResolver)

---

## Private PyPI / Artifactory

For all three integration levels, private indexes are supported:

```bash
# CLI
dep-resolver resolve requirements.txt \
  --index-url https://my.artifactory.com/artifactory/api/pypi/pypi-local/simple \
  --extra-index-url https://pypi.org

# Or set environment variables
export DEP_RESOLVER_INDEX_URL=https://my.artifactory.com/...
dep-resolver resolve requirements.txt
```

For Artifactory with authentication:
```bash
dep-resolver resolve requirements.txt \
  --index-url https://user:token@my.artifactory.com/api/pypi/pypi-local/simple
```

---

## Troubleshooting

**`dep-resolver: command not found`**
Run `which dep-resolver` (or `where dep-resolver` on Windows). If missing, install via `pipx install dep-resolver` and ensure pipx's bin dir is in PATH.

**`Resolution error: Package 'X' not found`**
The package may be on a private index. Add `--index-url` or `--extra-index-url`.

**Slow resolution**
First run fetches metadata from PyPI; subsequent runs use the cache. Run `dep-resolver cache info` to see cache size. Use `--no-cache` only for debugging.

**Conflicts in transitive deps**
Run with `--format diff` to see the full conflict graph. Consider:
- Loosening constraints on the conflicting package
- Running with `--pre` to check if a pre-release resolves it
- Using `dep-resolver-mcp` → `explain_conflict` for AI-assisted analysis

**Plugin won't build**
Ensure JDK 17 is set: `./gradlew -version` should show Java 17. Set `JAVA_HOME` if needed.
