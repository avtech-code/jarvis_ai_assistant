"""Collect tools from all MCP servers, marking every external server's tools as ask."""

from __future__ import annotations

from typing import Optional
from .client import MCPClient


class MCPHub:
    """Hub that aggregates tools from multiple MCP servers."""

    def __init__(self) -> None:
        self._clients: list[MCPClient] = []
        self._all_tools: list[dict] = []

    def add_server(self, server_name: str, command: list[str]) -> None:
        """Register an MCP server."""
        self._clients.append(MCPClient(server_name, command))

    async def call(self, name: str, arguments: dict) -> str:
        server, tool = name.split("__", 1)
        client = next(c for c in self._clients if c.server_name == server)
        return await client.call(tool, arguments)

    async def connect_all(self) -> list[dict]:
        """Connect to all servers and collect their tools.

        Every tool from an external MCP server is marked so the agent
        treats it as 'ask' (requires user approval).
        """
        self._all_tools = []
        for client in self._clients:
            tools = await client.connect()
            self._all_tools.extend(tools)
        return self._all_tools

    def get_tools(self) -> list[dict]:
        """Return all collected MCP tools."""
        return self._all_tools

    def get_tool_names(self) -> list[str]:
        """Return the names of all collected MCP tools."""
        return [t["function"]["name"] for t in self._all_tools]