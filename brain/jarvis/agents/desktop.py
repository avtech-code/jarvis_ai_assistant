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
from typing import Optional, Callable, Awaitable
import asyncio
import time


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
    """Sends action requests to the body and handles every reply type."""

    def __init__(
        self,
        send_fn: Callable[[DesktopAction], Awaitable[ActionReply]],
        max_retries: int = 2,
    ) -> None:
        self.send_fn = send_fn
        self.max_retries = max_retries
        self.denied_actions: set[str] = set()  # actions that were denied, never retry

    async def send_action(self, action: DesktopAction) -> ActionReply:
        """Send an action request to the body and return the reply."""
        return await self.send_fn(action)

    async def execute_with_handling(
        self,
        action: DesktopAction,
    ) -> tuple[str, str]:
        """Execute an action with full reply handling.

        Returns (outcome, reason) where outcome is one of:
        - "ok": action succeeded
        - "denied": action was denied (will not be retried)
        - "needs_approval": waiting for user approval
        - "failed": action failed after retries
        - "stopped": task ended by emergency stop
        """
        # Never retry an action that was previously denied
        action_key = f"{action.action_type}:{action.payload}"
        if action_key in self.denied_actions:
            return (
                "denied",
                f"action {action.action_type} was previously denied and will not be retried",
            )

        retries = 0
        while retries <= self.max_retries:
            reply = await self.send_fn(action)

            if reply.status == "ok":
                return ("ok", reply.reason)

            if reply.status == "denied":
                # Never retry a denied action in another form
                self.denied_actions.add(action_key)
                return ("denied", reply.reason)

            if reply.status == "needs_approval":
                # Wait for user approval (handled on the body side)
                return ("needs_approval", reply.reason)

            if reply.status == "stopped":
                # Emergency stop - end the task
                return ("stopped", reply.reason)

            if reply.status == "failed":
                retries += 1
                if retries > self.max_retries:
                    return ("failed", reply.reason)
                # Brief backoff before retry
                await asyncio.sleep(0.1 * retries)
                continue

            # Unknown status - treat as failed
            retries += 1
            if retries > self.max_retries:
                return ("failed", f"unknown status: {reply.status}")

        return ("failed", "max retries exceeded")
