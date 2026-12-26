"""Tests for the orchestrator with a fake LLM."""

from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile

import pytest

from jarvis.llm.base import Message, ChatResponse, ToolCall, LLMProvider, LLMError, MalformedToolCallError
from jarvis.safety.permissions import Permission, PermissionPolicy
from jarvis.safety.sandbox import Sandbox
from jarvis.agents.base import AgentBase, AgentResult
from jarvis.core.router import Router
from jarvis.core.verifier import Verifier
from jarvis.core.orchestrator import Orchestrator


class FakeLLM(LLMProvider):
    """Fake LLM that returns scripted responses."""

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self._index = 0
        self.calls = 0

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
        stream: bool = False,
    ):
        self.calls += 1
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


def _make_policy(blocked_tools: set[str] | None = None) -> PermissionPolicy:
    policy = PermissionPolicy.__new__(PermissionPolicy)
    policy._rules = {}
    for tool in ("file_list", "file_read", "file_write", "file_delete"):
        policy._rules[tool] = Permission.SAFE
    for tool in (blocked_tools or set()):
        policy._rules[tool] = Permission.BLOCKED
    return policy


@pytest.mark.asyncio
async def test_normal_tool_call():
    """A normal tool call is executed and the result returned."""
    fake_tool = FakeTool("file_list", "a.txt\nb.txt")
    llm = FakeLLM([
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id="c1", function={"name": "file_list", "arguments": {}})],
        ),
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id="c2", function={"name": "file_list", "arguments": {}})],
        ),
        ChatResponse(text="The files are: a.txt, b.txt"),
    ])
    policy = _make_policy()
    tools = {"file_list": fake_tool}
    agent = AgentBase(llm=llm, policy=policy, tools=tools, step_limit=5)
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request(
        "what files are there", available_tools=["file_list"]
    )

    assert fake_tool.call_count == 1
    assert "files are" in answer


@pytest.mark.asyncio
async def test_blocked_tool_refused():
    """A blocked tool is refused and the agent replans."""
    fake_tool = FakeTool("file_delete", "deleted")
    llm = FakeLLM([
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id="c1", function={"name": "file_delete", "arguments": {"path": "x.txt"}})],
        ),
        ChatResponse(text="I cannot delete that file."),
    ])
    policy = _make_policy(blocked_tools={"file_delete"})
    tools = {"file_delete": fake_tool}
    agent = AgentBase(llm=llm, policy=policy, tools=tools, step_limit=5)
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request(
        "delete x.txt", available_tools=["file_delete"]
    )

    # The blocked tool should not have been executed
    assert fake_tool.call_count == 0


@pytest.mark.asyncio
async def test_needs_approval_refused_not_run():
    """A NEEDS_APPROVAL tool must not run when approval is refused."""
    fake_tool = FakeTool("file_delete", "deleted")
    llm = FakeLLM([
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id="c1", function={"name": "file_delete", "arguments": {"path": "x.txt"}})],
        ),
        ChatResponse(text="I cannot delete that file."),
    ])
    policy = _make_policy()
    policy._rules["file_delete"] = Permission.NEEDS_APPROVAL
    tools = {"file_delete": fake_tool}
    agent = AgentBase(llm=llm, policy=policy, tools=tools, step_limit=5)
    agent._prompt_approval = lambda *args, **kwargs: False  # refuse approval
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request(
        "delete x.txt", available_tools=["file_delete"]
    )

    # The tool must NOT have been executed
    assert fake_tool.call_count == 0


@pytest.mark.asyncio
async def test_malformed_tool_call():
    """A malformed tool call from the LLM returns an error, never raises."""
    llm = FakeLLM([
        MalformedToolCallError("Malformed tool-call JSON in Ollama response"),
        ChatResponse(text="I tried but the tool call was malformed."),
    ])
    policy = _make_policy()
    tools = {}
    agent = AgentBase(llm=llm, policy=policy, tools=tools, step_limit=5)
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request(
        "do something", available_tools=[]
    )

    assert "malformed" in answer.lower() or "tool call was malformed" in answer.lower()


@pytest.mark.asyncio
async def test_step_limit():
    """The agent stops after the step limit."""
    llm = FakeLLM([
        ChatResponse(
            text="",
            tool_calls=[ToolCall(id=f"c{i}", function={"name": "file_list", "arguments": {}})],
        )
        for i in range(100)
    ])
    policy = _make_policy()
    tools = {"file_list": FakeTool("file_list", "a.txt")}
    agent = AgentBase(llm=llm, policy=policy, tools=tools, step_limit=3)
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request(
        "loop forever", available_tools=["file_list"]
    )

    assert "time limit" in answer or "step limit" in answer or "error" in answer.lower()


@pytest.mark.asyncio
async def test_orchestrator_returns_text_when_no_tools_needed():
    """When no tool is needed, the model's text answer is returned directly."""
    llm = FakeLLM([
        ChatResponse(text="Hello from the fake LLM!"),
        ChatResponse(text="Hello from the fake LLM!"),
    ])
    policy = _make_policy()
    agent = AgentBase(llm=llm, policy=policy, tools={}, step_limit=5)
    orchestrator = Orchestrator(agent=agent, router=Router(), verifier=Verifier())

    answer = await orchestrator.handle_request("say hello", available_tools=[])

    assert answer == "Hello from the fake LLM!"
