"""File tools that work only through safety/sandbox.py."""

from __future__ import annotations

from typing import Optional
from ..safety.sandbox import Sandbox
from .base import FILE_TOOL_SCHEMAS


class FilesAgent:
    """File operations confined to the workspace sandbox."""

    def __init__(self, sandbox: Sandbox, project: str = "default") -> None:
        self.sandbox = sandbox
        self.project = project

    def list_files(self, path: str = "") -> str:
        """List files in the project workspace."""
        try:
            entries = self.sandbox.list(self.project, path)
            if not entries:
                return "(empty)"
            return "\n".join(entries)
        except Exception as exc:  # noqa: BLE001
            return f"Error: {exc}"

    def read_file(self, path: str) -> str:
        """Read a file from the project workspace."""
        try:
            data = self.sandbox.read(self.project, path)
            return data.decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001
            return f"Error: {exc}"

    def write_file(self, path: str, content: str) -> str:
        """Write a file to the project workspace."""
        try:
            self.sandbox.write(self.project, path, content.encode("utf-8"))
            return f"Wrote {len(content)} bytes to {path}"
        except Exception as exc:  # noqa: BLE001
            return f"Error: {exc}"

    def delete_file(self, path: str) -> str:
        """Delete a file from the project workspace."""
        try:
            self.sandbox.delete(self.project, path)
            return f"Deleted {path}"
        except Exception as exc:  # noqa: BLE001
            return f"Error: {exc}"


def make_file_tools(
    sandbox: Sandbox, project: str = "default"
) -> tuple[dict[str, Callable], dict[str, dict]]:
    """Create file tool callables and their schemas for the agent loop.

    Returns (tools, tool_schemas) where tools maps name -> callable and
    tool_schemas maps name -> JSON schema dict.
    """
    from typing import Callable

    agent = FilesAgent(sandbox, project=project)
    tools: dict[str, Callable] = {
        "file_list": agent.list_files,
        "file_read": agent.read_file,
        "file_write": agent.write_file,
        "file_delete": agent.delete_file,
    }
    return tools, FILE_TOOL_SCHEMAS
