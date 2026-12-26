"""Tests for the bridge layer."""

from __future__ import annotations

import asyncio
from pathlib import Path
import json
import tempfile

import pytest

from jarvis.bridge.server import BridgeServer, create_token_file
from jarvis.bridge.messages import (
    ActionRequest,
    ActionResult,
    ApprovalNeeded,
    BridgeMessage,
    Hello,
    LeaseRequest,
    LeaseGranted,
    parse_message,
)
from jarvis.agents.desktop import DesktopAgent, DesktopAction, ActionReply


def test_create_token_file_creates_file_with_correct_permissions():
    """create_token_file creates a file with owner-only permissions."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        token = create_token_file(token_path)
        assert len(token) > 0
        assert token_path.exists()

        import stat

        mode = stat.S_IMODE(token_path.stat().st_mode)
        assert mode == 0o600, f"expected 0600, got {oct(mode)}"


@pytest.mark.asyncio
async def test_bridge_server_starts_and_accepts_connection():
    """BridgeServer starts on 127.0.0.1 and accepts an authenticated connection."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        token = create_token_file(token_path)

        received = []

        async def on_message(data):
            received.append(data)

        server = BridgeServer(
            host="127.0.0.1", port=8797, token_file=token_path, on_message=on_message
        )
        await server.start()
        try:
            import websockets

            async with websockets.connect("ws://127.0.0.1:8797") as ws:
                await ws.send(json.dumps({"type": "hello", "token": token}))
                await ws.send(json.dumps({"type": "ping"}))
                await asyncio.sleep(0.1)
        finally:
            await server.stop()

    assert len(received) >= 1
    assert received[0]["type"] == "ping"


@pytest.mark.asyncio
async def test_bridge_server_rejects_wrong_token():
    """BridgeServer rejects a connection with a wrong token."""
    with tempfile.TemporaryDirectory() as tmp:
        token_path = Path(tmp) / "bridge_secret"
        create_token_file(token_path)

        server = BridgeServer(host="127.0.0.1", port=8796, token_file=token_path)
        await server.start()
        try:
            import websockets

            try:
                async with websockets.connect("ws://127.0.0.1:8796") as ws:
                    await ws.send(json.dumps({"type": "hello", "token": "wrong"}))
                    try:
                        await asyncio.wait_for(ws.recv(), timeout=2.0)
                        assert False, "Expected connection to be closed"
                    except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
                        pass
            except websockets.exceptions.ConnectionClosed:
                pass
        finally:
            await server.stop()


@pytest.mark.asyncio
async def test_desktop_agent_denied_not_retried():
    """DesktopAgent denies and never retries the same action in another form."""
    async def send_denied(action: DesktopAction) -> ActionReply:
        return ActionReply(status="denied", reason="action blocked by policy")

    async def send_lease_request(task_id: str) -> bool:
        return True

    agent = DesktopAgent(send_fn=send_denied, send_lease_request=send_lease_request)

    result = await agent.send_action("pay", {"amount": 100})
    assert result.status == "denied"
    assert "blocked" in result.reason

    # Same action should be denied immediately without sending again
    async def send_ok(action: DesktopAction) -> ActionReply:
        return ActionReply(status="ok", reason="should not be called")

    agent2 = DesktopAgent(send_fn=send_ok, send_lease_request=send_lease_request)
    agent2.denied_actions.add("pay:{'amount': 100}")
    result2 = await agent2.send_action("pay", {"amount": 100})
    assert result2.status == "denied"
    assert "previously denied" in result2.reason


def test_action_request_and_result_message_roundtrip():
    """ActionRequest and ActionResult serialize/deserialize correctly."""
    req = ActionRequest(task_id="t1", action_type="click", payload={"x": 100, "y": 200})
    req_json = req.model_dump()
    parsed_req = parse_message(req_json)
    assert isinstance(parsed_req, ActionRequest)
    assert parsed_req.task_id == "t1"
    assert parsed_req.action_type == "click"

    res = ActionResult(task_id="t1", status="ok", reason="click performed")
    res_json = res.model_dump()
    parsed_res = parse_message(res_json)
    assert isinstance(parsed_res, ActionResult)
    assert parsed_res.status == "ok"
