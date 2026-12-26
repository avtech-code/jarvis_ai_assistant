"""Run task parts with asyncio: task ids, status, timeouts, cancel, error isolation.

All model calls go through llm/pool.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional, Dict, List, Set
import asyncio
import time

from ..core.planner import TaskPart, Plan
from .plan import SharedPlan, PlanStep
from .graph import ready_parts
from ..llm.pool import ModelPool


@dataclass
class TaskResult:
    """Result of a single task part."""

    part_id: str
    status: str  # "done", "failed", "cancelled", "timeout"
    output: Optional[str] = None
    error: Optional[str] = None


class TaskManager:
    """Runs task parts concurrently with asyncio.

    Features:
    - Task ids and status tracking
    - Per-task timeout
    - Cancel support
    - Error isolation: one failing part does not stop others
    - Model calls go through llm/pool.py for concurrency limiting
    - max_parallel_tasks limits concurrent task execution
    """

    def __init__(
        self,
        pool: ModelPool,
        max_parallel_tasks: int = 4,
        default_timeout: float = 60.0,
    ) -> None:
        self.pool = pool
        self.max_parallel_tasks = max_parallel_tasks
        self.default_timeout = default_timeout
        self._tasks: Dict[str, asyncio.Task] = {}
        self._results: Dict[str, TaskResult] = {}
        self._cancelled: Set[str] = set()
        self._lock = asyncio.Lock()
        self._running_semaphore = asyncio.Semaphore(max_parallel_tasks)

    async def run_plan(
        self,
        plan: Plan,
        part_runner: Callable[[TaskPart], object],  # returns coroutine or value
    ) -> Dict[str, TaskResult]:
        """Run all parts of a plan, respecting dependencies and parallelism.

        `part_runner(part)` is called for each part. It should return the part's output.
        """
        dependencies = {p.id: p.depends_on for p in plan.parts}
        part_map = {p.id: p for p in plan.parts}
        completed: Set[str] = set()
        failed: Set[str] = set()
        running: Set[str] = set()

        while True:
            # Find ready parts
            ready = ready_parts(dependencies, completed, running, failed)
            ready = [p for p in ready if p not in self._cancelled]

            if not ready:
                if not running:
                    break  # nothing running and nothing ready -> done
                # Wait for at least one running task to finish
                done, _ = await asyncio.wait(
                    list(self._tasks.values()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    part_id = self._find_part_id(task)
                    if part_id is None:
                        continue
                    try:
                        result = await task
                        self._results[part_id] = result
                        if result.status == "done":
                            completed.add(part_id)
                        else:
                            failed.add(part_id)
                    except Exception as exc:  # noqa: BLE001
                        failed.add(part_id)
                        self._results[part_id] = TaskResult(
                            part_id=part_id,
                            status="failed",
                            error=str(exc),
                        )
                    running.discard(part_id)
                    del self._tasks[part_id]
                continue

            # Launch ready parts (limited by max_parallel_tasks semaphore)
            for part_id in ready:
                if part_id in self._cancelled:
                    continue
                part = part_map[part_id]
                await self._running_semaphore.acquire()
                running.add(part_id)
                task = asyncio.create_task(self._run_part(part, part_runner))
                self._tasks[part_id] = task
                # Release semaphore when task completes
                task.add_done_callback(lambda _: self._running_semaphore.release())

            # Wait for at least one to complete if there are running tasks
            if running:
                done, _ = await asyncio.wait(
                    list(self._tasks.values()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    part_id = self._find_part_id(task)
                    if part_id is None:
                        continue
                    try:
                        result = await task
                        self._results[part_id] = result
                        if result.status == "done":
                            completed.add(part_id)
                        else:
                            failed.add(part_id)
                    except Exception as exc:  # noqa: BLE001
                        failed.add(part_id)
                        self._results[part_id] = TaskResult(
                            part_id=part_id,
                            status="failed",
                            error=str(exc),
                        )
                    running.discard(part_id)
                    del self._tasks[part_id]

        # Parts blocked by a failed dependency still need a result
        for part_id in dependencies:
            if part_id not in self._results and part_id not in self._cancelled:
                self._results[part_id] = TaskResult(
                    part_id=part_id, status="failed", error="dependency failed"
                )

        # Mark cancelled parts
        for part_id in self._cancelled:
            if part_id not in self._results:
                self._results[part_id] = TaskResult(
                    part_id=part_id, status="cancelled"
                )

        return self._results

    async def _run_part(self, part: TaskPart, part_runner: Callable) -> TaskResult:
        """Run a single part with timeout and error isolation."""
        try:
            result = await asyncio.wait_for(
                self._call_runner(part_runner, part),
                timeout=self.default_timeout,
            )
            if isinstance(result, TaskResult):
                return result
            return TaskResult(part_id=part.id, status="done", output=str(result))
        except asyncio.CancelledError:
            return TaskResult(part_id=part.id, status="cancelled")
        except asyncio.TimeoutError:
            return TaskResult(
                part_id=part.id, status="timeout", error="part timed out"
            )
        except Exception as exc:  # noqa: BLE001
            return TaskResult(
                part_id=part.id, status="failed", error=str(exc)
            )

    async def _call_runner(self, part_runner: Callable, part: TaskPart):
        """Call the part runner, handling both sync and async functions."""
        if asyncio.iscoroutinefunction(part_runner):
            return await part_runner(part)
        result = part_runner(part)
        if asyncio.iscoroutine(result):
            return await result
        return result

    def _find_part_id(self, task: asyncio.Task) -> Optional[str]:
        """Find the part id associated with a task."""
        for part_id, t in self._tasks.items():
            if t is task:
                return part_id
        return None

    def cancel(self, part_id: str) -> None:
        """Cancel a running task by part id."""
        self._cancelled.add(part_id)
        task = self._tasks.get(part_id)
        if task is not None:
            task.cancel()

    def cancel_all(self) -> None:
        """Cancel all running tasks."""
        for part_id in list(self._tasks.keys()):
            self.cancel(part_id)

    def results(self) -> Dict[str, TaskResult]:
        """Return all results so far (read-only)."""
        return dict(self._results)

    def status(self, part_id: str) -> Optional[str]:
        """Return the status of a part."""
        result = self._results.get(part_id)
        if result is not None:
            return result.status
        if part_id in self._tasks:
            return "running"
        if part_id in self._cancelled:
            return "cancelled"
        return None