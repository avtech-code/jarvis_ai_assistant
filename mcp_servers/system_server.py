"""MCP server exposing safe system tools: current time and system info."""

from __future__ import annotations

import asyncio
import platform
from datetime import datetime
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent


server = Server("jarvis-system")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="current_time",
            description="Get the current date and time",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        ),
        Tool(
            name="system_info",
            description="Get basic system information",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "current_time":
        now = datetime.now().isoformat()
        return [TextContent(type="text", text=now)]

    if name == "system_info":
        info = {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        }
        return [TextContent(type="text", text=str(info))]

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
