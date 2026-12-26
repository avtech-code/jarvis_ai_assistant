"""Tests for the planner: model-produced plan with Pydantic validation, single-part fallback."""

from __future__ import annotations

from pathlib import Path
import asyncio
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from jarvis.core.planner import Planner, Plan, TaskPart
from jarvis.llm.base import LLMProvider, ChatResponse, Message
from jarvis.tasks.manager import TaskManager
from jarvis.llm.pool import ModelPool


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


@pytest.mark.asyncio
async def test_planner_model_produces_website_plan():
    """Planner uses the model to split a website request into HTML/CSS/JS parts."""
    plan_json = (
        '{"parts": ['
        '{"id": "html", "description": "Write HTML structure", "depends_on": [], "output_file": "index.html"},'
        '{"id": "css", "description": "Write CSS styles", "depends_on": ["html"], "output_file": "style.css"},'
        '{"id": "js", "description": "Write JavaScript", "depends_on": ["html"], "output_file": "script.js"}'
        "]}"
    )
    llm = FakeLLM([ChatResponse(text=plan_json)])
    planner = Planner(llm=llm)
    plan = await planner.split("make a small website")

    assert len(plan.parts) == 3
    ids = {p.id for p in plan.parts}
    assert ids == {"html", "css", "js"}
    assert llm.calls == 1


@pytest.mark.asyncio
async def test_planner_single_part_fallback_when_model_fails():
    """Planner falls back to a single part when the model cannot produce a valid plan."""
    llm = FakeLLM([ChatResponse(text="not valid json at all")])
    planner = Planner(llm=llm)
    plan = await planner.split("Tell me a joke")

    assert len(plan.parts) == 1
    assert plan.parts[0].id == "main"
    assert plan.parts[0].description == "Tell me a joke"
    assert plan.parts[0].depends_on == []


@pytest.mark.asyncio
async def test_planner_single_part_for_simple_request():
    """A simple request that doesn't need splitting returns a single part."""
    llm = FakeLLM([])
    planner = Planner(llm=llm)
    plan = await planner.split("What is the capital of France?")

    assert len(plan.parts) == 1
    assert plan.parts[0].id == "main"
    assert plan.parts[0].description == "What is the capital of France?"


@pytest.mark.asyncio
async def test_planner_concurrent_limit():
    """Max parallel tasks should limit concurrent workers."""
    from jarvis.tasks.manager import TaskManager
    from jarvis.llm.pool import ModelPool

    class TrackingManager:
        """Tracks concurrent task execution."""

        def __init__(self) -> None:
            self.current = 0
            self.max_seen = 0

        async def run_part(self, part: TaskPart) -> str:
            self.current += 1
            self.max_seen = max(self.max_seen, self.current)
            await asyncio.sleep(0.05)  # Simulate work
            self.current -= 1
            return f"output for {part.id}"

    # Create a manager with limit=2
    pool = ModelPool(limit=4)
    manager = TaskManager(pool=pool, max_parallel_tasks=2)

    parts = [
        TaskPart(id=f"part{i}", description=f"Task {i}", depends_on=[], output_file=f"file{i}.txt")
        for i in range(5)
    ]
    plan = Plan(parts=parts)

    tracking_manager = TrackingManager()
    results = await manager.run_plan(plan, tracking_manager.run_part)

    assert tracking_manager.max_seen <= 2, f"Max concurrent tasks exceeded: {tracking_manager.max_seen}"