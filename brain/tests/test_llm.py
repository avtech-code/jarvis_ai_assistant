"""Tests for the LLM layer with a fake Ollama HTTP server."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jarvis.llm.base import (
    Message,
    ChatResponse,
    LLMError,
    OllamaError,
    LLMTimeoutError,
    MalformedToolCallError,
)
from jarvis.llm.ollama_client import OllamaClient
from jarvis.llm.pool import ModelPool


def _mock_httpx_client(json_data: dict, status_code: int = 200) -> MagicMock:
    """Create a mock httpx.AsyncClient that returns the given JSON."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = json_data
    mock_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    return mock_client


@pytest.mark.asyncio
async def test_normal_text_reply():
    """A normal text reply returns a ChatResponse with text."""
    mock_client = _mock_httpx_client(
        {"message": {"role": "assistant", "content": "Hello, world!"}}
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        client = OllamaClient(model="test-model")
        result = await client.chat([Message(role="user", content="Hi")])

    assert isinstance(result, ChatResponse)
    assert not isinstance(result, LLMError)
    assert result.text == "Hello, world!"
    assert result.tool_calls is None


@pytest.mark.asyncio
async def test_tool_call():
    """A tool-call reply returns a ChatResponse with tool_calls."""
    mock_client = _mock_httpx_client(
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "function": {
                            "name": "get_weather",
                            "arguments": {"city": "London"},
                        },
                    }
                ],
            }
        }
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        client = OllamaClient(model="test-model")
        result = await client.chat(
            [Message(role="user", content="What's the weather in London?")],
            tools=[{"type": "function", "function": {"name": "get_weather"}}],
        )

    assert isinstance(result, ChatResponse)
    assert result.text is None
    assert result.tool_calls is not None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].id == "call_1"
    assert result.tool_calls[0].name == "get_weather"


@pytest.mark.asyncio
async def test_malformed_tool_call_retried_then_error():
    """Malformed tool-call JSON is retried once, then returns MalformedToolCallError."""
    malformed_resp = MagicMock()
    malformed_resp.status_code = 200
    malformed_resp.json.return_value = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "call_1", "function": None}],  # function is None -> malformed
        }
    }
    malformed_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=malformed_resp)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = OllamaClient(model="test-model")
        result = await client.chat([Message(role="user", content="Hi")])

    # Should have been called twice (original + retry)
    assert mock_client.post.call_count == 2
    assert isinstance(result, MalformedToolCallError)


@pytest.mark.asyncio
async def test_timeout():
    """A timeout returns LLMTimeoutError, never raises."""
    import httpx

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=httpx.TimeoutException("timeout"))
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = OllamaClient(model="test-model", timeout=0.001)
        result = await client.chat([Message(role="user", content="Hi")])

    assert isinstance(result, LLMTimeoutError)
    assert "timed out" in str(result)


@pytest.mark.asyncio
async def test_connection_error():
    """A connection error returns OllamaError, never raises."""
    import httpx

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=httpx.ConnectError("conn refused"))
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = OllamaClient(model="test-model")
        result = await client.chat([Message(role="user", content="Hi")])

    assert isinstance(result, OllamaError)
    assert "connect" in str(result).lower()


@pytest.mark.asyncio
async def test_pool_respects_limit():
    """The pool semaphore limits concurrent executions."""
    pool = ModelPool(limit=2)
    concurrent = 0
    max_concurrent = 0

    async def task():
        nonlocal concurrent, max_concurrent
        async with pool:
            concurrent += 1
            max_concurrent = max(max_concurrent, concurrent)
            await asyncio.sleep(0.02)
            concurrent -= 1

    await asyncio.gather(*[task() for _ in range(5)])
    assert max_concurrent <= 2, f"Pool exceeded limit: {max_concurrent} > 2"


@pytest.mark.asyncio
async def test_pool_run_executes():
    """ModelPool.run executes a function within the semaphore."""
    pool = ModelPool(limit=3)

    async def work(x: int) -> int:
        await asyncio.sleep(0.01)
        return x * 2

    result = await pool.run(lambda: work(5))
    assert result == 10
