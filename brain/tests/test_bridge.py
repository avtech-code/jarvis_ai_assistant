"""Tests for the bridge layer: messages, server auth, reconnect."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from jarvis.bridge.messages import (
    Hello,
    Ping,
    Pong,
    ActionRequest,
    ActionResult,
    ApprovalNeeded,
    LeaseGranted,
    LeaseRevoked,
    Stop,
    Event,
    parse_message,
    AnyBridgeMessage,
)
from jarvis.bridge.server import BridgeServer, create_token_file
from jarvis.bridge.reconnect import ReconnectHandler


# ---- Message parsing tests ----


def test_hello_message():
    """Hello message parses correctly."""
    msg = parse_message({"type": "hello", "token": "secret123"})
    assert isinstance(msg, Hello)
    assert msg.token == "secret123"


def test_ping_pong_messages():
    """Ping and pong messages parse."""
    ping = parse_message({"type": "ping"})
    assert isinstance(ping, Ping)
    pong = parse_message({"type": "pong"})
    assert isinstance(pong, Pong)


def test_action_request_result():
    """ActionRequest and ActionResult parse."""
    req = parse_message(
        {
            "type": "action_request",
            "task_id": "t1",
            "action_type": "click",
            "payload": {"x": 100, "y": 200},
        }
    )
    assert isinstance(req, ActionRequest)
    assert req.task_id == "t1"
    assert req.action_type == "click"
    assert req.payload == {"x": 100, "y": 200}

    res = parse_message(
        {
            "type": "action_result",
            "task_id": "t1",
            "status": "ok",
            "reason": "done",
        }
    )
    assert isinstance(res, ActionResult)
    assert res.status == "ok"


def test_all_status_values():
    """All action_result status values parse."""
    for status in ("ok", "denied", "needs_approval", "failed", "stopped"):
        msg = parse_message(
            {"type": "action_result", "task_id": "t1", "status": status, "reason": "r"}
        )
        assert msg.status == status


def test_approval_needed():
    """ApprovalNeeded message parses."""
    msg = parse_message(
        {"type": "approval_needed", "task_id": "t1", "action": "click button"}
    )
    assert isinstance(msg, ApprovalNeeded)
    assert msg.action == "click button"


def test_lease_messages():
    """LeaseGranted and LeaseRevoked parse."""
    granted = parse_message(
        {
            "type": "lease_granted",
            "task_id": "t1",
            "expiry": "2026-12-25T12:00:00Z",
        }
    )
    assert isinstance(granted, LeaseGranted)
    assert granted.expiry == "2026-12-25T12:00:00Z"

    revoked = parse_message(
        {"type": "lease_revoked", "task_id": "t1", "reason": "disconnect"}
    )
    assert isinstance(revoked, LeaseRevoked)
    assert revoked.reason == "disconnect"


def test_stop_event():
    """Stop and Event parse."""
    stop = parse_message({"type": "stop", "reason": "emergency"})
    assert isinstance(stop, Stop)
    assert stop.reason == "emergency"

    event = parse_message(
        {"type": "event", "kind": "user_input", "data": {"key": "x"}}
    )
    assert isinstance(event, Event)
    assert event.kind == "user_input"


def test_unknown_type_raises():
    """Unknown message type raises ValueError."""
    with pytest.raises(ValueError):
        parse_message({"type": "unknown_type"})


# ---- Token file tests ----


def test_create_token_file_owner_only():
    """create_token_file creates a file with owner-only permissions."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        token = create_token_file(token_path)
        assert len(token) > 0
        assert token_path.exists()

        # Check permissions: owner-only (0600)
        import stat

        mode = stat.S_IMODE(token_path.stat().st_mode)
        assert mode == 0o600, f"expected 0600, got {oct(mode)}"

        # Reading the file returns the same token
        assert token_path.read_text().strip() == token


def test_create_token_file_idempotent():
    """Calling create_token_file twice returns the same token."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        t1 = create_token_file(token_path)
        t2 = create_token_file(token_path)
        assert t1 == t2


# ---- Server auth tests ----


@pytest.mark.asyncio
async def test_server_rejects_wrong_token():
    """Server rejects a connection with a wrong token."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        create_token_file(token_path)

        server = BridgeServer(host="127.0.0.1", port=8799, token_file=token_path)
        await server.start()
        try:
            import websockets

            # Connect with wrong token
            try:
                async with websockets.connect("ws://127.0.0.1:8799") as ws:
                    await ws.send(json.dumps({"type": "hello", "token": "wrong"}))
                    # Should be closed by server
                    try:
                        await asyncio.wait_for(ws.recv(), timeout=2.0)
                        assert False, "Expected connection to be closed"
                    except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
                        pass  # expected
            except websockets.exceptions.ConnectionClosed:
                pass  # expected
        finally:
            await server.stop()


@pytest.mark.asyncio
async def test_server_accepts_correct_token():
    """Server accepts a connection with the correct token."""
    received = []

    async def on_message(data):
        received.append(data)

    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        token = create_token_file(token_path)

        server = BridgeServer(
            host="127.0.0.1", port=8798, token_file=token_path, on_message=on_message
        )
        await server.start()
        try:
            import websockets

            async with websockets.connect("ws://127.0.0.1:8798") as ws:
                await ws.send(json.dumps({"type": "hello", "token": token}))
                await ws.send(json.dumps({"type": "ping"}))
                await asyncio.sleep(0.1)
        finally:
            await server.stop()

    assert len(received) >= 1
    assert received[0]["type"] == "ping"


# ---- Reconnect handler tests ----


@pytest.mark.asyncio
async def test_reconnect_handler_revokes_lease():
    """ReconnectHandler revokes the active lease on disconnect."""
    revoked_ids = []

    async def on_lease_revoked(task_id):
        revoked_ids.append(task_id)

    handler = ReconnectHandler(on_lease_revoked=on_lease_revoked)
    handler.set_lease("task-123")
    await handler.handle_disconnect()
    assert revoked_ids == ["task-123"]
    # Lease should be cleared after revocation
    assert handler._active_lease_task_id is None


@pytest.mark.asyncio
async def test_reconnect_handler_no_lease():
    """ReconnectHandler with no active lease does nothing on disconnect."""
    called = False

    async def on_lease_revoked(task_id):
        nonlocal called
        called = True

    handler = ReconnectHandler(on_lease_revoked=on_lease_revoked)
    await handler.handle_disconnect()
    assert not called


@pytest.mark.asyncio
async def test_reconnect_handler_on_disconnect():
    """ReconnectHandler calls on_disconnect callback."""
    disconnect_called = False

    async def on_disconnect():
        nonlocal disconnect_called
        disconnect_called = True

    handler = ReconnectHandler(on_disconnect=on_disconnect)
    await handler.handle_disconnect()
    assert disconnect_called
