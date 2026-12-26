"""Shared agent loop: ask model, check permissions, run tool, repeat."""

from __future__ import annotations

from ..tasks.background import in_background


from dataclasses import dataclass, field
from typing import Callable, Optional
import asyncio
import time
import inspect

from ..llm.base import LLMProvider, Message, ChatResponse, ToolCall
from ..safety.permissions import PermissionPolicy, Permission


@dataclass
class AgentResult:
    ok: bool
    text: str = ""
    error: Optional[str] = None
    tool_calls_made: int = 0


# Real JSON schemas for file tools, with descriptions and parameters.
FILE_TOOL_SCHEMAS: dict[str, dict] = {
    "file_list": {
        "description": "List files and directories inside the workspace project.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path inside the workspace project to list (defaults to project root).",
                }
            },
            "additionalProperties": False,
        },
    },
    "file_read": {
        "description": "Read the contents of a file inside the workspace project.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path of the file to read inside the workspace project.",
                }
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    "file_write": {
        "description": "Write text content to a file inside the workspace project. Creates the file if it does not exist; overwrites if it does.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path of the file to write inside the workspace project.",
                },
                "content": {
                    "type": "string",
                    "description": "Text content to write to the file.",
                }
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    "file_delete": {
        "description": "Delete a file inside the workspace project.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path of the file to delete inside the workspace project.",
                }
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}


class AgentBase:
    """Base agent loop with step limit, time limit, and permission checks."""

    def __init__(
        self,
        llm: LLMProvider,
        policy: PermissionPolicy,
        tools: dict[str, Callable],
        tool_schemas: Optional[dict[str, dict]] = None,
        step_limit: int = 10,
        time_limit_seconds: float = 30.0,
        confirm: Optional[Callable] = None,
        needs_confirm: Optional[Callable[[str, dict], bool]] = None,
    ) -> None:
        self.llm = llm
        self.confirm = confirm
        self.needs_confirm = needs_confirm
        self.policy = policy
        self.tools = tools
        self.tool_schemas = tool_schemas or {}
        self.step_limit = step_limit
        self.time_limit_seconds = time_limit_seconds

    async def run(
        self,
        user_request: str,
        tool_names: Optional[list[str]] = None,
    ) -> AgentResult:
        """Run the agent loop: ask model, check permissions, run tools, repeat."""
        start_time = time.monotonic()
        messages: list[Message] = [
            Message(role="system", content="You are a helpful assistant. Use tools when needed."),
            Message(role="user", content=user_request),
        ]
        steps = 0
        tool_calls_made = 0

        while steps < self.step_limit:
            # Check time limit
            if time.monotonic() - start_time > self.time_limit_seconds:
                return AgentResult(
                    ok=False,
                    error="time limit exceeded",
                    tool_calls_made=tool_calls_made,
                )

            steps += 1

            # Ask the model
            available_tools = self._tool_schemas(tool_names)
            response = await self.llm.chat(messages, tools=available_tools)

            if isinstance(response, Exception):
                return AgentResult(
                    ok=False,
                    error=str(response),
                    tool_calls_made=tool_calls_made,
                )

            if response.text and not response.tool_calls:
                # Model gave a final text answer
                messages.append(Message(role="assistant", content=response.text))
                return AgentResult(
                    ok=True,
                    text=response.text,
                    tool_calls_made=tool_calls_made,
                )

            # Handle tool calls
            if response.tool_calls:
                # Store assistant message with tool_calls in Ollama format
                messages.append(
                    Message(
                        role="assistant",
                        content=response.text or "",
                        tool_calls=response.tool_calls,
                    )
                )

                for tc in response.tool_calls:
                    # Check permission
                    perm = self.policy.check(tc.function.get("name", ""))
                    if perm == Permission.BLOCKED:
                        tool_result = f"Tool {tc.function.get('name', tc.name)} is blocked by policy."
                        messages.append(
                            Message(
                                role="tool",
                                content=tool_result,
                                name=tc.function.get("name", ""),
                            )
                        )
                        continue
                    ask = perm != Permission.SAFE
                    # A safe tool can still be risky for some arguments
                    # (e.g. overwriting an existing file).
                    if not ask and self.needs_confirm is not None:
                        ask = self.needs_confirm(tc.name, tc.arguments)
                    if ask:
                        # ASK or NEEDS_APPROVAL: only SAFE runs without approval
                        approved = self._prompt_approval(
                            tc.function.get("name", ""), tc.function.get("arguments", {})
                        )
                        if inspect.isawaitable(approved):
                            approved = await approved
                        if not approved:
                            tool_result = f"Tool {tc.function.get('name', tc.name)} not approved by user."
                            messages.append(
                                Message(
                                    role="tool",
                                    content=tool_result,
                                    name=tc.function.get("name", ""),
                                )
                            )
                            continue

                    # Run the tool
                    tool_name = tc.function.get("name", "")
                    tool_func = self.tools.get(tool_name)
                    if not tool_func:
                        tool_result = f"Unknown tool: {tool_name}"
                        messages.append(
                            Message(
                                role="tool",
                                content=tool_result,
                                name=tool_name,
                            )
                        )
                        continue

                    try:
                        tool_args = tc.function.get("arguments", {})
                        # Support both async functions and callable objects with async __call__
                        if asyncio.iscoroutinefunction(tool_func):
                            result = await tool_func(**tool_args)
                        elif inspect.iscoroutinefunction(
                            getattr(tool_func, "__call__", None)
                        ):
                            result = await tool_func(**tool_args)
                        else:
                            potential = tool_func(**tool_args)
                            if asyncio.iscoroutine(potential):
                                result = await potential
                            else:
                                result = potential
                    except Exception as exc:  # noqa: BLE001
                        tool_result = f"Tool error: {exc}"
                    else:
                        tool_result = str(result)

                    tool_calls_made += 1
                    messages.append(
                        Message(
                            role="tool",
                            content=tool_result,
                            name=tool_name,
                        )
                    )

        return AgentResult(
            ok=False,
            error="step limit exceeded",
            tool_calls_made=tool_calls_made,
        )

    def _tool_schemas(self, tool_names: Optional[list[str]]) -> list[dict]:
        """Build tool schemas for the LLM from available tools.

        Returns real descriptions and JSON parameter schemas, not placeholders.
        """
        schemas: list[dict] = []
        names = tool_names or list(self.tools.keys())
        for name in names:
            if name in self.tools:
                schema = self.tool_schemas.get(
                    name,
                    {
                        "description": f"Tool: {name}",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": True,
                        },
                    },
                )
                schemas.append(
                    {
                        "type": "function",
                        "function": {
                            "name": name,
                            "description": schema["description"],
                            "parameters": schema["parameters"],
                        },
                    }
                )
        return schemas

    def _prompt_approval(self, tool_name: str, arguments: dict):
        """Ask the console for approval (Phase 4 text-only flow)."""
        if in_background.get():
            return False  # nobody is there to approve
        if self.confirm is not None:
            return self.confirm(f"Approve tool call '{tool_name}' with args {arguments}?")
        try:
            answer = input(
                f"Approve tool call '{tool_name}' with args {arguments}? (y/n): "
            )
            return answer.strip().lower() == "y"
        except (EOFError, KeyboardInterrupt):
            return False