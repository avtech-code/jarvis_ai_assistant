"""Connect to MCP servers and expose their tools."""

from __future__ import annotations

from typing import Optional
import asyncio


class MCPClient:
    """Client for a single MCP server.

    This is a thin wrapper so the hub can collect tools from multiple servers.
    The official MCP Python SDK (mcp.server / mcp.client) is used underneath.
    """

    def __init__(self, server_name: str, command: list[str]) -> None:
        self.server_name = server_name
        self.command = command
        self._session: Optional[object] = None
        self._tools: list[dict] = []

    def _params(self):
        from mcp import StdioServerParameters

        return StdioServerParameters(command=self.command[0], args=self.command[1:])

    async def call(self, tool: str, arguments: dict) -> str:
        """Start the server, run one tool and return its text."""
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client

        async with stdio_client(self._params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, arguments)
                return "\n".join(getattr(c, "text", "") for c in result.content)

    async def connect(self) -> list[dict]:
        """Connect and return the server's tools marked as external (ask)."""
        try:
            from mcp.client.stdio import stdio_client
            from mcp import ClientSession

            async with stdio_client(self._params()) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.list_tools()
                    for tool in result.tools:
                        self._tools.append(
                            {
                                "type": "function",
                                "function": {
                                    "name": f"{self.server_name}__{tool.name}",
                                    "description": tool.description or f"MCP tool from {self.server_name}",
                                    "parameters": getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {
                                        "type": "object",
                                        "properties": {},
                                        "additionalProperties": True,
                                    },
                                },
                            }
                        )
        except Exception as exc:  # noqa: BLE001
            # MCP SDK may not be installed or server may fail; degrade gracefully
            print(f"MCP client {self.server_name} unavailable: {exc}")

        return self._tools

    def get_tools(self) -> list[dict]:
        """Return collected tools (all marked as external/ask)."""
        return self._tools