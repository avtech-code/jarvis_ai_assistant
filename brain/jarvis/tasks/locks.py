"""Brain-side queue for desktop tasks; the body's lease is the truth.

This is only a queue to coordinate which task wants the desktop.
The body's lease (issued by lease.rs in Rust) is the authoritative source.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class LockRequest:
    """A request for the desktop lock from a task."""

    task_id: str
    action_type: str
    future: asyncio.Future = field(compare=False)


class DesktopLockQueue:
    """A queue of tasks waiting for the desktop lock.

    The actual lease is held by the body. This queue only orders requests.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[LockRequest] = asyncio.Queue()
        self._current: Optional[str] = None

    async def request(self, task_id: str, action_type: str) -> asyncio.Future:
        """Request the desktop lock for a task. Returns a future that resolves
        when the lock is granted (or denied)."""
        loop = asyncio.get_event_loop()
        future: asyncio.Future = loop.create_future()
        request = LockRequest(
            task_id=task_id,
            action_type=action_type,
            future=future,
        )
        await self._queue.put(request)
        return future

    def grant(self, task_id: str) -> bool:
        """Grant the lock to a task. Returns True if granted."""
        if self._current is not None:
            return False
        self._current = task_id
        return True

    def release(self, task_id: str) -> None:
        """Release the lock if held by the given task."""
        if self._current == task_id:
            self._current = None

    def current_holder(self) -> Optional[str]:
        """Return the task id that currently holds the lock, if any."""
        return self._current

    async def process_next(self) -> Optional[LockRequest]:
        """Process the next request in the queue."""
        try:
            request = self._queue.get_nowait()
            return request
        except asyncio.QueueEmpty:
            return None

    def queue_size(self) -> int:
        """Return the number of pending requests."""
        return self._queue.qsize()
