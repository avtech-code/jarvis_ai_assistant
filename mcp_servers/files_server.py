"""MCP server exposing safe file tools: list and read files inside the workspace."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent


server = Server("jarvis-files")
WORKSPACE = Path(sys.argv[1] if len(sys.argv) > 1 else "workspace").resolve()


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="file_list",
            description="List files in the workspace",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside workspace"}
                },
                "additionalProperties": False,
            },
        ),
        Tool(
            name="file_read",
            description="Read a file inside the workspace",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside workspace"}
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "file_list":
        path = Path(arguments.get("path", ""))
        full = (WORKSPACE / path).resolve()
        if not full.is_relative_to(WORKSPACE):
            return [TextContent(type="text", text="Error: path escapes workspace")]
        if not full.is_dir():
            return [TextContent(type="text", text="Error: not a directory")]
        entries = sorted(p.name for p in full.iterdir())
        return [TextContent(type="text", text="\n".join(entries) if entries else "(empty)")]

    if name == "file_read":
        path = Path(arguments["path"])
        full = (WORKSPACE / path).resolve()
        if not full.is_relative_to(WORKSPACE):
            return [TextContent(type="text", text="Error: path escapes workspace")]
        if not full.is_file():
            return [TextContent(type="text", text="Error: not a file")]
        data = full.read_bytes()
        return [TextContent(type="text", text=data.decode("utf-8", errors="replace"))]

    return [TextContent(type="text", text=f"Error: unknown tool {name}")]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())