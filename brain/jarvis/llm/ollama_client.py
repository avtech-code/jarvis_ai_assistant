"""Call Ollama /api/chat with tools and parse tool_calls."""

from __future__ import annotations

from typing import List, Optional, Union
import httpx

from .base import (
    Message,
    ToolCall,
    ChatResponse,
    LLMError,
    OllamaError,
    LLMTimeoutError,
    MalformedToolCallError,
    LLMProvider,
)


class OllamaClient(LLMProvider):
    """Client for Ollama's /api/chat endpoint."""

    def __init__(
        self,
        host: str = "127.0.0.1:11434",
        model: str = "qwen2.5:0.5b",
        timeout: float = 30.0,
    ) -> None:
        self.base_url = f"http://{host}"
        self.model = model
        self.timeout = timeout

    async def chat(
        self,
        messages: List[Message],
        tools: Optional[List[dict]] = None,
        stream: bool = False,
    ) -> Union[ChatResponse, LLMError]:
        """Send a chat request to Ollama. Retries once on malformed tool calls."""
        payload: dict = {
            "model": self.model,
            "messages": [self._to_wire(m) for m in messages],
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools

        for attempt in range(2):
            result = await self._post_chat(payload)
            if isinstance(result, MalformedToolCallError) and attempt == 0:
                continue  # retry once on malformed tool calls
            return result

        return MalformedToolCallError("Failed to parse tool calls after retry")

    @staticmethod
    def _to_wire(m: Message) -> dict:
        """Keep tool calls and tool names, or the model repeats the same call."""
        out: dict = {"role": m.role, "content": m.content}
        if m.tool_calls:
            out["tool_calls"] = [{"function": tc.function} for tc in m.tool_calls]
        if m.role == "tool" and m.name:
            out["tool_name"] = m.name
        return out

    async def _post_chat(
        self, payload: dict
    ) -> Union[ChatResponse, LLMError]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat", json=payload
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException:
            return LLMTimeoutError("Ollama request timed out")
        except httpx.ConnectError:
            return OllamaError("Cannot connect to Ollama")
        except httpx.HTTPStatusError as exc:
            return OllamaError(f"Ollama HTTP error: {exc.response.status_code}")
        except Exception as exc:  # noqa: BLE001
            return OllamaError(f"Unexpected Ollama error: {exc}")

        return self._parse_response(data)

    def _parse_response(
        self, data: dict
    ) -> Union[ChatResponse, LLMError]:
        message = data.get("message", {})
        content = message.get("content") or None
        tool_calls_raw = message.get("tool_calls")

        if not tool_calls_raw:
            return ChatResponse(text=content)

        tool_calls: List[ToolCall] = []
        for tc in tool_calls_raw:
            try:
                function = tc.get("function", {})
                tool_calls.append(
                    ToolCall(
                        id=tc.get("id", ""),
                        type=tc.get("type", "function"),
                        function={
                            "name": function.get("name", ""),
                            "arguments": function.get("arguments", {}),
                        },
                    )
                )
            except Exception:  # noqa: BLE001
                return MalformedToolCallError(
                    "Malformed tool-call JSON in Ollama response"
                )

        return ChatResponse(text=content, tool_calls=tool_calls)