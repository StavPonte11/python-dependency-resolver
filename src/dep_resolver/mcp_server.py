"""
MCP Server for dep-resolver.

Exposes the following tools to Claude/AI assistants:
  - resolve_dependencies   : Resolve a requirements.txt or pyproject.toml
  - check_package_versions : Get available versions for a specific package
  - explain_conflict       : Get a human-readable explanation of a conflict
  - clear_cache            : Clear the local metadata cache

Usage:
  dep-resolver mcp-serve            # stdio (default, for Claude Desktop)
  dep-resolver mcp-serve --port 8765  # HTTP SSE (for web clients)
"""
from __future__ import annotations

import json
import logging
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import Tool, TextContent, CallToolResult
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False


def _require_mcp() -> None:
    if not MCP_AVAILABLE:
        print(
            "ERROR: 'mcp' package not installed.\n"
            "Install it with: pip install mcp",
            file=sys.stderr,
        )
        sys.exit(1)


# ──────────────────────────────────────────────────────────────
# Tool schemas
# ──────────────────────────────────────────────────────────────

TOOLS = [
    {
        "name": "resolve_dependencies",
        "description": (
            "Resolve Python dependencies to the most advanced compatible versions. "
            "Accepts a requirements.txt or pyproject.toml file path (or inline content), "
            "and returns the resolved pinned versions with any conflict details."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Absolute path to requirements.txt or pyproject.toml",
                },
                "content": {
                    "type": "string",
                    "description": "Inline requirements.txt content (alternative to file_path)",
                },
                "file_format": {
                    "type": "string",
                    "enum": ["requirements_txt", "pyproject_toml"],
                    "description": "Format hint when using 'content'",
                },
                "python_version": {
                    "type": "string",
                    "description": "Target Python version e.g. '3.11'",
                },
                "platform": {
                    "type": "string",
                    "enum": ["linux", "darwin", "win32"],
                    "description": "Target platform",
                },
                "allow_prereleases": {
                    "type": "boolean",
                    "default": False,
                    "description": "Allow pre-release versions",
                },
                "index_url": {
                    "type": "string",
                    "description": "Custom PyPI index URL for private registries",
                },
                "extra_index_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Additional index URLs",
                },
                "output_format": {
                    "type": "string",
                    "enum": ["txt", "json", "diff"],
                    "default": "json",
                    "description": "Output format",
                },
                "include_groups": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Poetry groups or optional-dep groups to include",
                },
                "update_inplace": {
                    "type": "boolean",
                    "default": False,
                    "description": "Update the pyproject.toml file in-place",
                },
            },
            "oneOf": [
                {"required": ["file_path"]},
                {"required": ["content"]},
            ],
        },
    },
    {
        "name": "check_package_versions",
        "description": "Get available versions for a specific package from PyPI (or private index).",
        "inputSchema": {
            "type": "object",
            "required": ["package"],
            "properties": {
                "package": {"type": "string", "description": "Package name"},
                "index_url": {
                    "type": "string",
                    "description": "Custom PyPI index URL",
                },
                "allow_prereleases": {
                    "type": "boolean",
                    "default": False,
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                    "description": "Maximum number of versions to return",
                },
            },
        },
    },
    {
        "name": "explain_conflict",
        "description": (
            "Given a set of conflicting requirements, explain why they conflict "
            "and suggest possible resolutions."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["requirements"],
            "properties": {
                "requirements": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of PEP 508 requirement strings that conflict",
                },
                "python_version": {"type": "string"},
            },
        },
    },
    {
        "name": "clear_cache",
        "description": "Clear the local PyPI metadata cache.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


# ──────────────────────────────────────────────────────────────
# Tool implementations
# ──────────────────────────────────────────────────────────────

async def handle_resolve_dependencies(args: dict[str, Any]) -> str:
    from dep_resolver.models import ResolverConfig
    from dep_resolver.resolver.provider import resolve_dependencies
    from dep_resolver.output.formatter import (
        format_requirements_txt,
        format_json,
        format_diff,
        patch_pyproject_toml,
    )

    # Get file content
    file_path: Optional[str] = args.get("file_path")
    content: Optional[str] = args.get("content")
    file_format: str = args.get("file_format", "requirements_txt")

    if file_path:
        path = Path(file_path)
        if not path.exists():
            return json.dumps({"error": f"File not found: {file_path}"})
        # Detect format from filename
        if path.name.lower() == "pyproject.toml":
            file_format = "pyproject_toml"
        else:
            file_format = "requirements_txt"
    elif content:
        # Write to temp file
        suffix = ".toml" if file_format == "pyproject_toml" else ".txt"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=suffix, delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)
    else:
        return json.dumps({"error": "Provide either 'file_path' or 'content'"})

    config = ResolverConfig(
        allow_prereleases=args.get("allow_prereleases", False),
        python_version=args.get("python_version"),
        platform=args.get("platform"),
        index_url=args.get("index_url", "https://pypi.org"),
        extra_index_urls=args.get("extra_index_urls", []),
        include_groups=args.get("include_groups", []),
        update_inplace=args.get("update_inplace", False),
    )

    requirements = []
    requires_python = None

    try:
        if file_format == "pyproject_toml":
            from dep_resolver.parser.pyproject_toml import parse_pyproject_toml
            requirements, requires_python = parse_pyproject_toml(
                path, include_groups=config.include_groups or None
            )
        else:
            from dep_resolver.parser.requirements_txt import parse_requirements_txt
            requirements = parse_requirements_txt(path)
    except Exception as e:
        return json.dumps({"error": f"Parse error: {e}"})

    if requires_python and not config.python_version:
        ver = requires_python.lstrip(">=<! ")
        if ver:
            config.python_version = ver

    result = resolve_dependencies(requirements, config)

    out_format = args.get("output_format", "json")

    if args.get("update_inplace") and file_path and file_format == "pyproject_toml":
        patch_pyproject_toml(Path(file_path), result)

    if out_format == "json":
        return format_json(result)
    elif out_format == "diff":
        return format_diff(requirements, result, color=False)
    else:
        return format_requirements_txt(result)


async def handle_check_package_versions(args: dict[str, Any]) -> str:
    from dep_resolver.resolver.pypi_client import PyPIClient

    package = args["package"]
    index_url = args.get("index_url", "https://pypi.org")
    allow_prereleases = args.get("allow_prereleases", False)
    limit = args.get("limit", 10)

    async with PyPIClient(
        index_url=index_url,
        allow_prereleases=allow_prereleases,
    ) as client:
        versions = await client.get_available_versions(package)

    return json.dumps({
        "package": package,
        "available_versions": versions[:limit],
        "total_count": len(versions),
        "latest": versions[0] if versions else None,
    }, indent=2)


async def handle_explain_conflict(args: dict[str, Any]) -> str:
    from dep_resolver.models import ResolverConfig
    from dep_resolver.parser.requirements_txt import parse_requirements_txt
    from dep_resolver.resolver.provider import resolve_dependencies

    req_strs = args["requirements"]
    python_version = args.get("python_version")

    # Write to temp requirements.txt and resolve
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write("\n".join(req_strs))
        tmp_path = Path(f.name)

    requirements = parse_requirements_txt(tmp_path)
    config = ResolverConfig(python_version=python_version)
    result = resolve_dependencies(requirements, config)

    if result.success:
        return json.dumps({
            "status": "resolved",
            "message": "No conflicts found. These requirements are compatible.",
            "resolved": {p.name: p.version for p in result.resolved},
        }, indent=2)
    else:
        explanations = []
        for c in result.conflicts:
            explanations.append({
                "package": c.package,
                "explanation": c.message,
                "constraints": [
                    {"requirer": r, "constraint": s}
                    for r, s in c.conflicting_constraints
                ],
            })
        return json.dumps({
            "status": "conflict",
            "conflicts": explanations,
            "suggestions": [
                "Try relaxing version constraints on conflicting packages",
                "Check if a newer version of one of the packages resolves the conflict",
                "Consider using 'dep-resolver resolve' with --pre to see if a pre-release helps",
            ],
        }, indent=2)


async def handle_clear_cache(_: dict[str, Any]) -> str:
    from dep_resolver.resolver.pypi_client import PyPIClient, _default_cache_dir
    import shutil

    target = _default_cache_dir() / "pypi"
    if target.exists():
        shutil.rmtree(target)
        return json.dumps({"status": "ok", "message": f"Cache cleared: {target}"})
    return json.dumps({"status": "ok", "message": "No cache found."})


TOOL_HANDLERS = {
    "resolve_dependencies": handle_resolve_dependencies,
    "check_package_versions": handle_check_package_versions,
    "explain_conflict": handle_explain_conflict,
    "clear_cache": handle_clear_cache,
}


# ──────────────────────────────────────────────────────────────
# MCP server
# ──────────────────────────────────────────────────────────────

async def run_mcp_server() -> None:
    _require_mcp()

    server = Server("dep-resolver")

    @server.list_tools()  # type: ignore[misc]
    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name=t["name"],
                description=t["description"],
                inputSchema=t["inputSchema"],
            )
            for t in TOOLS
        ]

    @server.call_tool()  # type: ignore[misc]
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
        try:
            result = await handler(arguments)
            return [TextContent(type="text", text=result)]
        except Exception as e:
            logger.exception("Tool %s failed", name)
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def serve() -> None:
    """Entry point for MCP stdio server."""
    _require_mcp()
    import asyncio
    asyncio.run(run_mcp_server())
