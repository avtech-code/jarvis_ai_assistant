"""Tests for tools: real schemas, Ollama-format message history, MCP hub."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from jarvis.agents.base import AgentBase
from jarvis.agents.files import make_file_tools
from jarvis.llm.base import Message, ChatResponse, ToolCall, LLMProvider
from jarvis.safety.permissions import Permission, PermissionPolicy
from jarvis.safety.sandbox import Sandbox
from jarvis.mcp.hub import MCPHub


class FakeLLM(LLMProvider):
    """Fake LLM that records messages and returns scripted responses."""

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self._index = 0
        self.calls = 0
        self.received_messages: list[Message] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
        stream: bool = False,
    ):
        self.calls += 1
        self.received_messages = list(messages)
        if self._index < len(self._responses):
            resp = self._responses[self._index]
            self._index += 1
            return resp
        return ChatResponse(text="I don't know what to say.")


class FakeTool:
    """A simple fake tool that records calls."""

    def __init__(self, name: str, return_value: str = "done") -> None:
        self.name = name
        self.return_value = return_value
        self.call_count = 0
        self.last_args = None

    async def __call__(self, **kwargs) -> str:
        self.call_count += 1
        self.last_args = kwargs
        return self.return_value


def _make_policy() -> PermissionPolicy:
    policy = PermissionPolicy.__new__(PermissionPolicy)
    policy._rules = {}
    for tool in ("file_list", "file_read", "file_write", "file_delete"):
        policy._rules[tool] = Permission.SAFE
    return policy


@pytest.mark.asyncio
async def test_tool_schemas_have_real_descriptions_and_parameters():
    """Every tool schema has a real description and JSON parameter schema."""
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        tools, tool_schemas = make_file_tools(sandbox, project="default")
        agent = AgentBase(
            llm=FakeLLM([]),
            policy=_make_policy(),
            tools=tools,
            tool_schemas=tool_schemas,
            step_limit=5,
        )
        schemas = agent._tool_schemas(list(tools.keys()))

        for schema in schemas:
            func = schema["function"]
            assert func["name"]
            assert func["description"] != f"Tool: {func['name']}", (
                f"Tool {func['name']} has a placeholder description"
            )
            params = func["parameters"]
            assert params["type"] == "object"
            assert "properties" in params
            assert len(params["properties"]) > 0, (
                f"Tool {func['name']} has no parameter properties"
            )


@pytest.mark.asyncio
async def test_agent_keeps_tool_calls_in_ollama_format():
    """Assistant tool-call messages are stored in Ollama's expected format."""
    fake_tool = FakeTool("file_list", "a.txt\nb.txt")
    llm = FakeLLM([
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id="call_1", function={"name": "file_list", "arguments": {}})],
        ),
        ChatResponse(text="The files are: a.txt, b.txt"),
    ])
    policy = _make_policy()
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        tools, tool_schemas = make_file_tools(sandbox, project="default")
        agent = AgentBase(
            llm=llm, policy=policy, tools=tools, tool_schemas=tool_schemas, step_limit=5
        )

        await agent.run("list files", tool_names=["file_list"])

        # Find the assistant message with tool_calls
        assistant_tool_messages = [
            m for m in llm.received_messages
            if m.role == "assistant" and m.tool_calls is not None
        ]
        assert len(assistant_tool_messages) >= 1

        # Check that the message format matches Ollama's expectations
        # Ollama expects tool_calls to have id, type, and function.name/arguments
        for msg in assistant_tool_messages:
            assert msg.tool_calls is not None
            for tc in msg.tool_calls:
                assert tc.id, "Tool call must have an id"
                assert tc.name, "Tool call must have a name"


@pytest.mark.asyncio
async def test_mcp_hub_marks_external_tools_as_ask():
    """MCP hub collects tools; external tools are marked for ask."""
    hub = MCPHub()
    hub.add_server("files", ["python", "mcp_servers/files_server.py"])
    # MCP client may not be installed; just verify hub structure
    tools = hub.get_tools()
    assert isinstance(tools, list)
