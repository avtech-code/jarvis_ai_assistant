"""Split a request into parts with explicit dependencies using the model."""

from __future__ import annotations

from pydantic import BaseModel, ValidationError
from typing import Optional
import json


class TaskPart(BaseModel):
    """A single part of a split request."""

    id: str
    description: str
    depends_on: list[str] = []
    output_file: Optional[str] = None  # file this part is responsible for


class Plan(BaseModel):
    """A plan: list of parts with dependencies."""

    parts: list[TaskPart]


class Planner:
    """Splits a user request into parts using the model.

    Prefers few parts, returning a single part when splitting would not help.
    Falls back to a single part when the model cannot produce a valid plan.
    """

    def __init__(self, llm=None) -> None:
        self.llm = llm

    def split(self, request: str) -> Plan:
        """Split a request into parts using the model.

        Asks the model to produce a JSON plan, validates it with Pydantic,
        and falls back to a single part if the model fails or the plan is
        invalid.
        """
        if self.llm is None:
            return self._single_part(request)

        import asyncio

        try:
            # Try to run the LLM synchronously if there's no running loop
            try:
                loop = asyncio.get_running_loop()
                # We're inside an event loop; can't use run_until_complete
                return self._single_part(request)
            except RuntimeError:
                # No running loop; safe to use asyncio.run
                response = asyncio.run(self._ask_model(request))
        except Exception:
            return self._single_part(request)

        return self._parse_plan(response, request)

    async def _ask_model(self, request: str):
        """Ask the model to produce a plan JSON."""
        system_prompt = (
            "You are a planning assistant. Split the user request into independent "
            "parts that can be worked on in parallel. Return ONLY a JSON object "
            'with a "parts" array. Each part has: "id" (short identifier), '
            '"description" (what to do), "depends_on" (list of part ids this part '
            'depends on), and optional "output_file" (filename this part writes). '
            "Prefer few parts - return a single part when splitting would not help. "
            f'User request: "{request}"'
        )
        response = await self.llm.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": request},
            ],
            tools=[],
        )
        if isinstance(response, Exception):
            return None
        return response

    def _parse_plan(self, response, request: str) -> Plan:
        """Parse the model's response into a Plan, with single-part fallback."""
        if response is None or not response.text:
            return self._single_part(request)

        try:
            # Extract JSON from the response (may be wrapped in code fences)
            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```", 2)[1] if "```" in text[3:] else text
                if text.startswith("\n"):
                    text = text[1:]
                if text.startswith("json"):
                    text = text[4:].lstrip()
            data = json.loads(text)
            plan = Plan.model_validate(data)
            if len(plan.parts) == 0:
                return self._single_part(request)
            return plan
        except (json.JSONDecodeError, ValidationError, ValueError, KeyError):
            return self._single_part(request)

    def _single_part(self, request: str) -> Plan:
        """Return a single-part plan as fallback."""
        return Plan(
            parts=[
                TaskPart(
                    id="main",
                    description=request,
                    depends_on=[],
                    output_file=None,
                )
            ]
        )
