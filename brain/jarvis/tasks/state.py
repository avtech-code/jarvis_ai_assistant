"""Task status that a frontend can read later."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class TaskState:
    """Serializable task status for frontend consumption."""

    part_id: str
    status: str  # pending, in_progress, done, failed, cancelled, timeout
    output: Optional[str] = None
    error: Optional[str] = None
    progress: float = 0.0  # 0.0 to 1.0


class TaskStateStore:
    """In-memory store of task states. A frontend can read from this."""

    def __init__(self) -> None:
        self._states: Dict[str, TaskState] = {}

    def set(self, part_id: str, state: TaskState) -> None:
        self._states[part_id] = state

    def update_status(self, part_id: str, status: str) -> None:
        if part_id in self._states:
            self._states[part_id].status = status
        else:
            self._states[part_id] = TaskState(part_id=part_id, status=status)

    def set_output(self, part_id: str, output: str) -> None:
        if part_id in self._states:
            self._states[part_id].output = output
            self._states[part_id].status = "done"
            self._states[part_id].progress = 1.0
        else:
            self._states[part_id] = TaskState(
                part_id=part_id, status="done", output=output, progress=1.0
            )

    def set_error(self, part_id: str, error: str) -> None:
        if part_id in self._states:
            self._states[part_id].status = "failed"
            self._states[part_id].error = error
        else:
            self._states[part_id] = TaskState(
                part_id=part_id, status="failed", error=error
            )

    def get(self, part_id: str) -> Optional[TaskState]:
        return self._states.get(part_id)

    def all(self) -> Dict[str, TaskState]:
        return dict(self._states)

    def summary(self) -> dict:
        """Return a summary count by status."""
        counts: Dict[str, int] = {}
        for state in self._states.values():
            counts[state.status] = counts.get(state.status, 0) + 1
        return counts
