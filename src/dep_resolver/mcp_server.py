"""MCP server for dep-resolver. stdio transport.

Entry point: dep-resolver-mcp. Requires mcp>=1.0 (optional dependency).
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any


def serve() -> None:
    """Start the MCP server (entry point for dep-resolver-mcp)."""
    try:
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
        from mcp.types import Tool, TextContent
    except ImportError:
        print("Error: mcp package not installed. Install with: pip install 'dep-resolver[mcp]'")
        raise SystemExit(1)

    server = Server("dep-resolver")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name="resolve_dependencies",
                description="Resolve Python dependencies from a file or inline content",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string", "description": "Path to requirements.txt or pyproject.toml"},
                        "content": {"type": "string", "description": "Inline requirements content"},
                        "python_version": {"type": "string", "description": "Target Python version"},
                        "platform": {"type": "string", "description": "Target platform"},
                        "allow_prereleases": {"type": "boolean", "default": False},
                        "index_url": {"type": "string", "default": "https://pypi.org"},
                        "include_groups": {"type": "array", "items": {"type": "string"}, "default": []},
                    },
                },
            ),
            Tool(
                name="check_package_versions",
                description="Check available versions of a package on PyPI",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "package_name": {"type": "string", "description": "Package name"},
                        "specifier": {"type": "string", "description": "Version specifier to filter"},
                    },
                    "required": ["package_name"],
                },
            ),
            Tool(
                name="explain_conflict",
                description="Explain a dependency conflict message",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "conflict_message": {"type": "string", "description": "The conflict message to explain"},
                    },
                    "required": ["conflict_message"],
                },
            ),
            Tool(
                name="clear_cache",
                description="Clear the dep-resolver disk cache",
                inputSchema={"type": "object", "properties": {}},
            ),
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        if name == "resolve_dependencies":
            return [TextContent(type="text", text=await _resolve(arguments))]
        elif name == "check_package_versions":
            return [TextContent(type="text", text=await _check_versions(arguments))]
        elif name == "explain_conflict":
            return [TextContent(type="text", text=_explain(arguments))]
        elif name == "clear_cache":
            return [TextContent(type="text", text=_clear_cache())]
        return [TextContent(type="text", text=f"Unknown tool: {name}")]

    import asyncio
    asyncio.run(stdio_server(server))


async def _resolve(args: dict[str, Any]) -> str:
    from dep_resolver.models import ResolverConfig
    from dep_resolver.parser import parse_requirements_txt, parse_pyproject_toml
    from dep_resolver.resolver import resolve_dependencies
    from dep_resolver.output.formatter import format_json

    config = ResolverConfig(
        python_version=args.get("python_version"),
        platform=args.get("platform"),
        allow_prereleases=args.get("allow_prereleases", False),
        index_url=args.get("index_url", "https://pypi.org"),
        include_groups=args.get("include_groups", []),
    )

    file_path = args.get("file_path")
    content = args.get("content")

    if file_path:
        path = Path(file_path)
        if path.suffix == ".toml":
            reqs, _ = parse_pyproject_toml(path, include_groups=config.include_groups)
        else:
            reqs = parse_requirements_txt(path)
    elif content:
        tmp = Path(tempfile.mktemp(suffix=".txt"))
        tmp.write_text(content, encoding="utf-8")
        try:
            reqs = parse_requirements_txt(tmp)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        return json.dumps({"error": "Either file_path or content must be provided"})

    result = resolve_dependencies(reqs, config)
    return format_json(result)


async def _check_versions(args: dict[str, Any]) -> str:
    import asyncio
    from dep_resolver.resolver.pypi_client_stdlib import PyPIClient
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version

    pkg = args["package_name"]
    spec_str = args.get("specifier")

    async with PyPIClient() as client:
        versions = await client.get_available_versions(pkg)

    if spec_str:
        spec = SpecifierSet(spec_str)
        versions = [v for v in versions if spec.contains(Version(v))]

    return json.dumps({"package": pkg, "versions": versions})


def _explain(args: dict[str, Any]) -> str:
    msg = args.get("conflict_message", "")
    explanation = (
        f"Conflict Analysis:\n\n"
        f"The error message:\n  {msg}\n\n"
        f"This typically means two or more packages require incompatible versions "
        f"of a shared dependency. To resolve:\n"
        f"1. Check which packages impose conflicting constraints\n"
        f"2. Try updating the constraining packages to newer versions\n"
        f"3. Consider relaxing version pins (use >= instead of ==)\n"
        f"4. Check if an alternative package exists without the conflict"
    )
    return explanation


def _clear_cache() -> str:
    from dep_resolver.models import ResolverConfig
    config = ResolverConfig()
    cache_path = config.cache_dir
    if cache_path and cache_path.exists():
        total = sum(f.stat().st_size for f in cache_path.rglob("*") if f.is_file())
        shutil.rmtree(cache_path)
        return f"Cleared {total} bytes from {cache_path}"
    return "Cache is already empty."
