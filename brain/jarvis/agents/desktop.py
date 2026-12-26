"""Send desktop action requests over the bridge and handle every reply.

Handles every action_result status:
- ok: continue
- denied: replan, never retry the same action in another form
- needs_approval: wait
- failed: retry or replan
- stopped: end the task
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Awaitable
import asyncio
import uuid


@dataclass
class ActionReply:
    """A reply from the body for a desktop action."""

    status: str  # ok, denied, needs_approval, failed, stopped
    reason: str


@dataclass
class DesktopAction:
    """A desktop action to be sent to the body."""

    task_id: str
    action_type: str
    payload: dict


class DesktopAgent:
    """Sends desktop action requests over the bridge and handles every reply type."""

    def __init__(
        self,
        send_fn: Callable[[DesktopAction], Awaitable[ActionReply]],
        send_lease_request: Callable[[str], Awaitable[bool]],
        max_retries: int = 2,
    ) -> None:
        self.send_fn = send_fn
        self.send_lease_request = send_lease_request
        self.max_retries = max_retries
        self.denied_actions: set[str] = set()  # actions that were denied, never retry

    async def send_action(self, action_type: str, payload: dict) -> ActionReply:
        """Send an action request to the body and return the reply.

        Args:
            action_type: Type of desktop action (click, type_text, key, observe, open_app)
            payload: Action-specific parameters

        Returns:
            ActionReply with status and reason.
        """
        # Check if this action was previously denied - never retry
        action_key = f"{action_type}:{payload}"
        if action_key in self.denied_actions:
            return ActionReply(status="denied", reason="action previously denied")

        retries = 0
        while retries <= self.max_retries:
            # The body revokes the lease after every attempt, so ask each time.
            task_id = f"task-{uuid.uuid4().hex[:8]}"
            if not await self.send_lease_request(task_id):
                return ActionReply(status="denied", reason="no valid desktop lease")

            reply = await self.send_fn(
                DesktopAction(task_id=task_id, action_type=action_type, payload=payload)
            )

            if reply.status == "ok":
                return reply

            if reply.status == "denied":
                # Never retry a denied action in another form
                # A lease problem is temporary, not a refusal of the action.
                if "lease" not in reply.reason:
                    self.denied_actions.add(action_key)
                return reply

            if reply.status == "needs_approval":
                return reply

            if reply.status == "stopped":
                return reply

            if reply.status == "failed":
                retries += 1
                if retries > self.max_retries:
                    return reply
                await asyncio.sleep(0.1 * retries)
                continue

            # Unknown status - treat as failed
            retries += 1
            if retries > self.max_retries:
                return reply

        return reply