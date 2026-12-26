"""Tests for the desktop agent handling every reply type."""

from __future__ import annotations

import asyncio

import pytest

from jarvis.agents.desktop import DesktopAgent, ActionReply


async def _make_agent(replies):
    """Create a DesktopAgent with a mock send_fn that returns replies in order."""
    reply_iter = iter(replies)

    async def send_fn(action: DesktopAction) -> ActionReply:
        try:
            return next(reply_iter)
        except StopIteration:
            return ActionReply(status="failed", reason="no more replies")

    async def send_lease_request(task_id: str) -> bool:
        return True

    return DesktopAgent(send_fn=send_fn, send_lease_request=send_lease_request)


@pytest.mark.asyncio
async def test_ok_reply_continues():
    """ok reply means continue."""
    agent = await _make_agent([
        ActionReply(status="ok", reason="click performed"),
    ])
    result = await agent.send_action("click", {"x": 100, "y": 200})
    assert result.status == "ok"
    assert result.reason == "click performed"


@pytest.mark.asyncio
async def test_denied_is_not_retried():
    """denied reply means replan, never retry the same action in another form."""
    agent = await _make_agent([
        ActionReply(status="denied", reason="action blocked by policy"),
    ])
    result = await agent.send_action("pay", {"amount": 100})
    assert result.status == "denied"
    assert "blocked" in result.reason

    # Same action should be denied immediately without sending again
    agent2 = await _make_agent([])  # no replies - should not be called
    agent2.denied_actions.add("pay:{'amount': 100}")
    result2 = await agent2.send_action("pay", {"amount": 100})
    assert result2.status == "denied"
    assert "previously denied" in result2.reason


@pytest.mark.asyncio
async def test_needs_approval_waits():
    """needs_approval reply means wait."""
    agent = await _make_agent([
        ActionReply(status="needs_approval", reason="user approval required"),
    ])
    result = await agent.send_action("send", {"message": "hello"})
    assert result.status == "needs_approval"
    assert "approval" in result.reason


@pytest.mark.asyncio
async def test_failed_retries_then_fails():
    """failed reply retries up to max_retries, then fails."""
    agent = await _make_agent([
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="failed", reason="temporary error"),
    ])
    result = await agent.send_action("click", {"x": 1, "y": 2})
    assert result.status == "failed"


@pytest.mark.asyncio
async def test_failed_then_succeeds_on_retry():
    """failed reply can succeed on retry."""
    agent = await _make_agent([
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="ok", reason="succeeded on retry"),
    ])
    result = await agent.send_action("click", {"x": 1, "y": 2})
    assert result.status == "ok"
    assert result.reason == "succeeded on retry"


@pytest.mark.asyncio
async def test_stopped_ends_task():
    """stopped reply ends the task."""
    agent = await _make_agent([
        ActionReply(status="stopped", reason="emergency stop pressed"),
    ])
    result = await agent.send_action("type", {"text": "hello"})
    assert result.status == "stopped"
    assert "emergency stop" in result.reason


@pytest.mark.asyncio
async def test_denied_action_different_payload_not_blocked():
    """A denied action with a different payload is not blocked (different action key)."""
    agent = await _make_agent([
        ActionReply(status="denied", reason="cannot delete system file"),
        ActionReply(status="ok", reason="user file deleted"),
    ])
    # First action denied
    result1 = await agent.send_action("delete", {"path": "/system/file"})
    assert result1.status == "denied"

    # Different payload - should be allowed (different action key)
    result2 = await agent.send_action("delete", {"path": "/user/file"})
    assert result2.status == "ok"


@pytest.mark.asyncio
async def test_desktop_agent_multiple_statuses():
    """The agent handles all status types in sequence."""
    replies = [
        ActionReply(status="ok", reason="read ok"),
        ActionReply(status="denied", reason="pay blocked"),
        ActionReply(status="needs_approval", reason="send needs approval"),
        ActionReply(status="failed", reason="temp fail"),
        ActionReply(status="ok", reason="retry ok"),
        ActionReply(status="stopped", reason="stop pressed"),
    ]
    agent = await _make_agent(replies)

    # ok
    result = await agent.send_action("read", {})
    assert result.status == "ok"

    # denied
    result = await agent.send_action("pay", {})
    assert result.status == "denied"

    # needs_approval
    result = await agent.send_action("send", {})
    assert result.status == "needs_approval"

    # failed then ok
    result = await agent.send_action("click", {})
    assert result.status == "ok"

    # stopped
    result = await agent.send_action("type", {})
    assert result.status == "stopped"