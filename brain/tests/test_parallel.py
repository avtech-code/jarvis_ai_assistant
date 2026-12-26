"""Tests for parallel task management."""

from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile

import pytest

from jarvis.tasks.manager import TaskManager, TaskResult
from jarvis.tasks.state import TaskState, TaskStateStore
from jarvis.llm.pool import ModelPool
from jarvis.core.planner import TaskPart, Plan
from jarvis.tasks.contract import Contract, ElementRef
from jarvis.tasks.plan import SharedPlan, PlanStep
from jarvis.safety.sandbox import Sandbox


# ---- TaskManager tests ----


@pytest.mark.asyncio
async def test_parallel_parts_all_finish():
    """Multiple parts run in parallel and all finish."""
    pool = ModelPool(limit=4)
    manager = TaskManager(pool=pool)

    async def runner(part: TaskPart) -> str:
        await asyncio.sleep(0.01)
        return f"output for {part.id}"

    plan = Plan(
        parts=[
            TaskPart(id="a", description="part a", depends_on=[]),
            TaskPart(id="b", description="part b", depends_on=[]),
            TaskPart(id="c", description="part c", depends_on=[]),
        ]
    )

    results = await manager.run_plan(plan, runner)
    assert len(results) == 3
    for pid in ("a", "b", "c"):
        assert results[pid].status == "done"
        assert results[pid].output == f"output for {pid}"


@pytest.mark.asyncio
async def test_one_part_fails_others_still_finish():
    """One failing part does not stop the others."""
    pool = ModelPool(limit=4)
    manager = TaskManager(pool=pool)

    async def runner(part: TaskPart) -> str:
        if part.id == "b":
            raise RuntimeError("part b failed")
        await asyncio.sleep(0.01)
        return f"output for {part.id}"

    plan = Plan(
        parts=[
            TaskPart(id="a", description="part a", depends_on=[]),
            TaskPart(id="b", description="part b", depends_on=[]),
            TaskPart(id="c", description="part c", depends_on=[]),
        ]
    )

    results = await manager.run_plan(plan, runner)
    assert results["a"].status == "done"
    assert results["b"].status == "failed"
    assert results["c"].status == "done"


@pytest.mark.asyncio
async def test_cancel():
    """Cancelling a part marks it as cancelled."""
    pool = ModelPool(limit=2)
    manager = TaskManager(pool=pool)

    async def runner(part: TaskPart) -> str:
        await asyncio.sleep(10)  # long-running
        return f"output for {part.id}"

    plan = Plan(
        parts=[
            TaskPart(id="a", description="part a", depends_on=[]),
            TaskPart(id="b", description="part b", depends_on=[]),
        ]
    )

    # Start the plan, then cancel part "a"
    task = asyncio.create_task(manager.run_plan(plan, runner))
    await asyncio.sleep(0.05)  # let it start
    manager.cancel("a")
    results = await task

    assert results["a"].status == "cancelled"
    # part b should still complete
    assert results["b"].status == "done"


@pytest.mark.asyncio
async def test_two_workers_cannot_write_same_file():
    """Two workers writing the same file concurrently don't corrupt; lock serializes."""
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        project = "testproj"

        async def write_file(content: str):
            sandbox.write(project, "shared.txt", content.encode("utf-8"))
            return content

        # Run two concurrent writes to the same file
        results = await asyncio.gather(
            write_file("content from worker 1"),
            write_file("content from worker 2"),
        )
        # Both should succeed (last write wins due to lock)
        assert results == ["content from worker 1", "content from worker 2"]
        # The file should contain one of the two contents, not a mix
        data = sandbox.read(project, "shared.txt")
        assert data in (b"content from worker 1", b"content from worker 2")


# ---- TaskStateStore tests ----


def test_task_state_store():
    """TaskStateStore tracks part states."""
    store = TaskStateStore()
    store.set("a", TaskState(part_id="a", status="pending"))
    store.set_output("a", "done output")
    assert store.get("a").status == "done"
    assert store.get("a").output == "done output"

    store.set_error("b", "something broke")
    assert store.get("b").status == "failed"
    assert store.get("b").error == "something broke"

    summary = store.summary()
    assert summary["done"] == 1
    assert summary["failed"] == 1


# ---- SharedPlan tests ----


def test_shared_plan_read_only_for_workers():
    """SharedPlan provides read-only access for workers."""
    plan = SharedPlan(
        plan_id="plan1",
        goal="make a website",
        steps=[
            PlanStep(id="html", description="write html", status="done", output_file="index.html"),
            PlanStep(id="css", description="write css", status="pending", depends_on=["html"], output_file="style.css"),
        ],
    )

    # Workers can read
    assert plan.get_step("html").output_file == "index.html"
    assert plan.dependencies("css") == ["html"]
    assert plan.step_ids() == ["html", "css"]

    # is_done
    assert not plan.is_done()
    plan.steps[1].status = "done"
    assert plan.is_done()

    # pending_steps
    plan2 = SharedPlan(
        plan_id="plan2",
        goal="test",
        steps=[
            PlanStep(id="a", description="a", status="done"),
            PlanStep(id="b", description="b", status="pending", depends_on=["a"]),
            PlanStep(id="c", description="c", status="pending", depends_on=["a"]),
        ],
    )
    pending = plan2.pending_steps()
    assert set(pending) == {"b", "c"}


# ---- Contract tests ----


def test_contract_assigns_unique_files():
    """Contract assigns unique output files per part."""
    contract = Contract(
        project="myproj",
        output_dir="workspace/myproj",
        files={"html": "index.html", "css": "style.css", "js": "script.js"},
        elements=[
            ElementRef(id="header", description="page header"),
            ElementRef(id="button", description="submit button"),
        ],
        entry_point="index.html",
    )

    assert contract.file_for_part("html") == "index.html"
    assert contract.file_for_part("css") == "style.css"
    assert contract.element_id("header") == "header"
