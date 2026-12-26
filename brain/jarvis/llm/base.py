"""Abstract chat interface supporting messages, tool schemas, and streaming."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Union
from pydantic import BaseModel


class ToolCall(BaseModel):
    """A single tool call requested by the model (Ollama format)."""

    id: str
    type: str = "function"
    function: dict  # {"name": str, "arguments": dict}

    @property
    def name(self) -> str:
        """Convenience access to function.name."""
        return self.function.get("name", "")

    @property
    def arguments(self) -> dict:
        """Convenience access to function.arguments."""
        return self.function.get("arguments", {})


class ChatResponse(BaseModel):
    """Response from the LLM: either text or tool calls."""

    text: Optional[str] = None
    tool_calls: Optional[List[ToolCall]] = None


class Message(BaseModel):
    """A single chat message (Ollama-compatible format)."""

    role: str
    content: str = ""
    name: Optional[str] = None  # for tool messages
    tool_calls: Optional[List[ToolCall]] = None  # for assistant messages


class LLMError(Exception):
    """Base typed error for LLM failures. Returned, never raised."""


class OllamaError(LLMError):
    """Ollama-specific error (connection, HTTP status, etc.)."""


class LLMTimeoutError(LLMError):
    """Request timed out."""


class MalformedToolCallError(LLMError):
    """Tool-call JSON from the model could not be parsed."""


class LLMProvider(ABC):
    """Abstract chat interface. Cloud providers can be added later without changing the orchestrator."""

    @abstractmethod
    async def chat(
        self,
        messages: List[Message],
        tools: Optional[List[dict]] = None,
        stream: bool = False,
    ) -> Union[ChatResponse, LLMError]:
        """Send a chat request and return a response or typed error."""
        ...
