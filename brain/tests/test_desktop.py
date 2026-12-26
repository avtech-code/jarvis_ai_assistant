"""Tests for the desktop agent handling every reply type."""

from __future__ import annotations

import asyncio

import pytest

from jarvis.agents.desktop import DesktopAgent, DesktopAction, ActionReply


async def _make_agent(replies):
    """Create a DesktopAgent with a mock send_fn that returns replies in order."""
    reply_iter = iter(replies)

    async def send_fn(action: DesktopAction) -> ActionReply:
        try:
            return next(reply_iter)
        except StopIteration:
            return ActionReply(status="failed", reason="no more replies")

    return DesktopAgent(send_fn=send_fn)


@pytest.mark.asyncio
async def test_ok_reply_continues():
    """ok reply means continue."""
    agent = await _make_agent([
        ActionReply(status="ok", reason="click performed"),
    ])
    action = DesktopAction(task_id="t1", action_type="click", payload={"x": 100, "y": 200})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "ok"
    assert reason == "click performed"


@pytest.mark.asyncio
async def test_denied_is_not_retried():
    """denied reply means replan, never retry the same action in another form."""
    agent = await _make_agent([
        ActionReply(status="denied", reason="action blocked by policy"),
    ])
    action = DesktopAction(task_id="t1", action_type="pay", payload={"amount": 100})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "denied"
    assert "blocked" in reason

    # Same action should be denied immediately without sending again
    agent2 = await _make_agent([])  # no replies - should not be called
    action2 = DesktopAction(task_id="t1", action_type="pay", payload={"amount": 100})
    # Manually add to denied_actions to simulate previous denial
    agent2.denied_actions.add("pay:{'amount': 100}")
    outcome2, reason2 = await agent2.execute_with_handling(action2)
    assert outcome2 == "denied"
    assert "previously denied" in reason2


@pytest.mark.asyncio
async def test_needs_approval_waits():
    """needs_approval reply means wait."""
    agent = await _make_agent([
        ActionReply(status="needs_approval", reason="user approval required"),
    ])
    action = DesktopAction(task_id="t1", action_type="send", payload={"message": "hello"})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "needs_approval"
    assert "approval" in reason


@pytest.mark.asyncio
async def test_failed_retries_then_fails():
    """failed reply retries up to max_retries, then fails."""
    agent = await _make_agent([
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="failed", reason="temporary error"),
    ])
    action = DesktopAction(task_id="t1", action_type="click", payload={"x": 1, "y": 2})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "failed"


@pytest.mark.asyncio
async def test_failed_then_succeeds_on_retry():
    """failed reply can succeed on retry."""
    agent = await _make_agent([
        ActionReply(status="failed", reason="temporary error"),
        ActionReply(status="ok", reason="succeeded on retry"),
    ])
    action = DesktopAction(task_id="t1", action_type="click", payload={"x": 1, "y": 2})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "ok"
    assert reason == "succeeded on retry"


@pytest.mark.asyncio
async def test_stopped_ends_task():
    """stopped reply ends the task."""
    agent = await _make_agent([
        ActionReply(status="stopped", reason="emergency stop pressed"),
    ])
    action = DesktopAction(task_id="t1", action_type="type", payload={"text": "hello"})
    outcome, reason = await agent.execute_with_handling(action)
    assert outcome == "stopped"
    assert "emergency stop" in reason


@pytest.mark.asyncio
async def test_denied_action_different_payload_not_blocked():
    """A denied action with a different payload is not blocked (different action key)."""
    agent = await _make_agent([
        ActionReply(status="denied", reason="cannot delete system file"),
        ActionReply(status="ok", reason="user file deleted"),
    ])
    # First action denied
    action1 = DesktopAction(task_id="t1", action_type="delete", payload={"path": "/system/file"})
    outcome1, _ = await agent.execute_with_handling(action1)
    assert outcome1 == "denied"

    # Different payload - should be allowed (different action key)
    action2 = DesktopAction(task_id="t1", action_type="delete", payload={"path": "/user/file"})
    outcome2, _ = await agent.execute_with_handling(action2)
    assert outcome2 == "ok"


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
    o, _ = await agent.execute_with_handling(DesktopAction("t1", "read", {}))
    assert o == "ok"

    # denied
    o, _ = await agent.execute_with_handling(DesktopAction("t1", "pay", {}))
    assert o == "denied"

    # needs_approval
    o, _ = await agent.execute_with_handling(DesktopAction("t1", "send", {}))
    assert o == "needs_approval"

    # failed then ok
    o, _ = await agent.execute_with_handling(DesktopAction("t1", "click", {}))
    assert o == "ok"

    # stopped
    o, _ = await agent.execute_with_handling(DesktopAction("t1", "type", {}))
    assert o == "stopped"
