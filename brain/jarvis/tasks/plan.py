"""The shared plan. Written once by the orchestrator, read-only for workers."""

from __future__ import annotations

from pydantic import BaseModel
from typing import Optional


class PlanStep(BaseModel):
    """A single step in the shared plan."""

    id: str
    description: str
    status: str = "pending"  # pending, in_progress, done, failed, cancelled
    depends_on: list[str] = []
    output_file: Optional[str] = None
    result: Optional[str] = None
    error: Optional[str] = None


class SharedPlan(BaseModel):
    """The shared plan. Write-once: orchestrator writes it, workers only read."""

    plan_id: str
    goal: str
    steps: list[PlanStep]

    def get_step(self, step_id: str) -> Optional[PlanStep]:
        """Get a step by id (read-only)."""
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    def step_ids(self) -> list[str]:
        """Return all step ids (read-only)."""
        return [step.id for step in self.steps]

    def dependencies(self, step_id: str) -> list[str]:
        """Return the dependencies of a step (read-only)."""
        step = self.get_step(step_id)
        if step is None:
            return []
        return step.depends_on

    def is_done(self) -> bool:
        """Return True if all steps are done or cancelled."""
        return all(s.status in ("done", "cancelled") for s in self.steps)

    def pending_steps(self) -> list[str]:
        """Return ids of steps that are pending and whose dependencies are done."""
        done_ids = {s.id for s in self.steps if s.status == "done"}
        pending = []
        for step in self.steps:
            if step.status != "pending":
                continue
            if all(dep in done_ids for dep in step.depends_on):
                pending.append(step.id)
        return pending

    def failed_steps(self) -> list[str]:
        """Return ids of failed steps."""
        return [s.id for s in self.steps if s.status == "failed"]
