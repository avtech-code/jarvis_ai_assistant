"""Handle WebSocket disconnects and revoke any active lease."""

from __future__ import annotations

from typing import Optional, Callable
import asyncio


class ReconnectHandler:
    """Handles WebSocket disconnections by revoking any active lease.

    On disconnect, the handler notifies the task manager so any active
    lease is treated as revoked.
    """

    def __init__(
        self,
        on_lease_revoked: Optional[Callable[[str], asyncio.Future | None]] = None,
        on_disconnect: Optional[Callable[[], asyncio.Future | None]] = None,
    ) -> None:
        self.on_lease_revoked = on_lease_revoked
        self.on_disconnect = on_disconnect
        self._active_lease_task_id: Optional[str] = None

    def set_lease(self, task_id: Optional[str]) -> None:
        """Record the currently active lease task id."""
        self._active_lease_task_id = task_id

    async def handle_disconnect(self) -> None:
        """Called when the WebSocket disconnects.

        Revokes the active lease (if any) and notifies the task manager.
        """
        if self._active_lease_task_id is not None:
            task_id = self._active_lease_task_id
            self._active_lease_task_id = None
            if self.on_lease_revoked is not None:
                result = self.on_lease_revoked(task_id)
                if result is not None:
                    await result

        if self.on_disconnect is not None:
            result = self.on_disconnect()
            if result is not None:
                await result
