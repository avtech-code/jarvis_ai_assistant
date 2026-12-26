"""Try one direct tool call first, and escalate to planning only when needed.

Rule: if the user's request matches exactly one available tool with all
required arguments inferable from the prompt, call it directly. Otherwise
escalate to planning (multi-step) via the orchestrator/planner.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class RouteDecision:
    direct_tool: Optional[str] = None
    escalate_to_plan: bool = False
    reason: str = ""


class Router:
    """Decides whether a request can be handled by one tool or needs planning."""

    def route(
        self,
        user_request: str,
        available_tools: list[str],
    ) -> RouteDecision:
        """Return a direct tool name or escalate to planning.

        Simple heuristic: single-word requests that match a tool name go direct.
        Anything multi-word or ambiguous escalates.
        """
        stripped = user_request.strip()
        if not stripped:
            return RouteDecision(escalate_to_plan=True, reason="empty request")

        # Direct match: request is exactly a known tool name
        if stripped in available_tools:
            return RouteDecision(
                direct_tool=stripped,
                reason=f"direct match to tool {stripped!r}",
            )

        # Otherwise escalate to planning
        return RouteDecision(
            escalate_to_plan=True,
            reason="request needs multiple steps or argument resolution",
        )
