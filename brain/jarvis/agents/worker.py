"""One generic agent that runs any single part. Same class for every part."""

from __future__ import annotations

from typing import Optional, Callable
import asyncio
import re
import time

from ..core.planner import TaskPart
from ..llm.base import LLMProvider, Message, ChatResponse, ToolCall
from ..safety.permissions import PermissionPolicy, Permission
from ..safety.sandbox import Sandbox
from ..tasks.contract import Contract


def _strip_code_fences(text: str) -> str:
    """Remove markdown code fences from text before writing to a file."""
    # Remove opening fence like ```html, ```css, ```javascript, etc.
    text = re.sub(r"^```\w*\s*\n", "", text, flags=re.MULTILINE)
    # Remove closing fence
    text = re.sub(r"\n```\s*$", "", text, flags=re.MULTILINE)
    return text.strip()


class Worker:
    """A generic agent that runs a single task part.

    Every part uses the same Worker class. Each worker writes only its own
    output files inside workspace/<project>/ through the sandbox.
    """

    def __init__(
        self,
        llm: LLMProvider,
        policy: PermissionPolicy,
        sandbox: Sandbox,
        project: str,
        contract: Contract,
        step_limit: int = 5,
        time_limit_seconds: float = 600.0,
    ) -> None:
        self.llm = llm
        self.policy = policy
        self.sandbox = sandbox
        self.project = project
        self.contract = contract
        self.step_limit = step_limit
        self.time_limit_seconds = time_limit_seconds

    async def run_part(self, part: TaskPart, part_input: Optional[str] = None) -> str:
        """Run a single part and return its output.

        The worker writes its output file (if any) through the sandbox.
        `part_input` includes the part description plus any dependency file
        contents that this part needs.
        """
        start = time.monotonic()
        user_content = part_input if part_input else part.description
        messages: list[Message] = [
            Message(
                role="system",
                content=(
                    "You are a worker agent. You complete ONE part of a larger task. "
                    f"Your part: {part.description}\n"
                    f"Contract files: {self.contract.files}\n"
                    f"Contract elements: {[e.id for e in self.contract.elements]}\n"
                    "Write your output to the sandbox if an output_file is specified. "
                    "Do not wrap code in markdown fences; output raw code only."
                ),
            ),
            Message(role="user", content=user_content),
        ]
        steps = 0

        while steps < self.step_limit:
            if time.monotonic() - start > self.time_limit_seconds:
                return f"Error: time limit exceeded for part {part.id}"

            steps += 1

            response = await self.llm.chat(messages, tools=[])

            if isinstance(response, Exception):
                return f"Error: {response}"

            if response.text and not response.tool_calls:
                messages.append(Message(role="assistant", content=response.text))

                # If this part has an output file, write it through the sandbox
                if part.output_file:
                    content = _strip_code_fences(response.text)
                    try:
                        self.sandbox.write(
                            self.project, part.output_file, content.encode("utf-8")
                        )
                        return f"Wrote {part.output_file} ({len(content)} bytes)"
                    except Exception as exc:  # noqa: BLE001
                        return f"Error writing {part.output_file}: {exc}"
                return response.text

            # Handle tool calls (if any)
            if response.tool_calls:
                messages.append(Message(role="assistant", content=response.text or "", tool_calls=response.tool_calls))
                for tc in response.tool_calls:
                    perm = self.policy.check(tc.name)
                    if perm == Permission.BLOCKED:
                        tool_result = f"Tool {tc.name} is blocked by policy."
                        messages.append(
                            Message(role="tool", content=tool_result, name=tc.name)
                        )
                        continue
                    if perm != Permission.SAFE:
                        tool_result = f"Tool {tc.name} requires approval (not available in worker)."
                        messages.append(
                            Message(role="tool", content=tool_result, name=tc.name)
                        )
                        continue

                    # Worker has no tools by default; unknown tool
                    tool_result = f"Unknown tool: {tc.name}"
                    messages.append(
                        Message(role="tool", content=tool_result, name=tc.name)
                    )

        return f"Error: step limit exceeded for part {part.id}"