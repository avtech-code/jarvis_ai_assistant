"""Pydantic models for every bridge message type.

Fields mirror body/src/bridge/messages.rs (serde) exactly.
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Optional, Any, Literal


ActionStatus = Literal["ok", "denied", "needs_approval", "failed", "stopped"]


class BridgeMessage(BaseModel):
    """Base bridge message."""

    type: str


class Hello(BridgeMessage):
    """Body authenticates with the secret token."""

    type: Literal["hello"] = "hello"
    token: str


class Ping(BridgeMessage):
    """Keep-alive heartbeat."""

    type: Literal["ping"] = "ping"


class Pong(BridgeMessage):
    """Keep-alive heartbeat reply."""

    type: Literal["pong"] = "pong"


class ActionRequest(BridgeMessage):
    """Brain requests a desktop action."""

    type: Literal["action_request"] = "action_request"
    task_id: str
    action_type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ActionResult(BridgeMessage):
    """Body replies to an action request."""

    type: Literal["action_result"] = "action_result"
    task_id: str
    status: ActionStatus
    reason: str


class ApprovalNeeded(BridgeMessage):
    """Body requests user approval for an action."""

    type: Literal["approval_needed"] = "approval_needed"
    task_id: str
    action: str


class LeaseRequest(BridgeMessage):
    """Brain requests a desktop lease."""

    type: Literal["lease_request"] = "lease_request"
    task_id: str


class LeaseGranted(BridgeMessage):
    """Body grants a desktop lease."""

    type: Literal["lease_granted"] = "lease_granted"
    task_id: str
    expiry: str


class LeaseGranted(BridgeMessage):
    """Body grants a desktop lease."""

    type: Literal["lease_granted"] = "lease_granted"
    task_id: str
    expiry: str


class LeaseRevoked(BridgeMessage):
    """Body revokes a desktop lease."""

    type: Literal["lease_revoked"] = "lease_revoked"
    task_id: str
    reason: str


class Stop(BridgeMessage):
    """Emergency stop."""

    type: Literal["stop"] = "stop"
    reason: str


class Event(BridgeMessage):
    """General asynchronous event from body to brain."""

    type: Literal["event"] = "event"
    kind: str
    data: dict[str, Any] = Field(default_factory=dict)


class AudioChunk(BridgeMessage):
    """Body streams captured microphone audio to the brain."""

    type: Literal["audio_chunk"] = "audio_chunk"
    task_id: Optional[str] = None
    sample_rate: int = 16000
    channels: int = 1
    format: str = "s16le"
    data: str  # base64-encoded PCM audio bytes
    is_speech: bool = False


class AudioPlayback(BridgeMessage):
    """Brain asks the body to play TTS audio."""

    type: Literal["audio_playback"] = "audio_playback"
    task_id: Optional[str] = None
    sample_rate: int = 22050
    channels: int = 1
    format: str = "s16le"
    data: str  # base64-encoded PCM audio bytes


class AudioPlaybackDone(BridgeMessage):
    """Body replies when playback of an audio_playback chunk finishes."""

    type: Literal["audio_playback_done"] = "audio_playback_done"
    task_id: Optional[str] = None


class BargeIn(BridgeMessage):
    """Body tells the brain the user started speaking during playback."""

    type: Literal["barge_in"] = "barge_in"
    task_id: Optional[str] = None
    reason: str = "user_speech_detected"


# Union of all message types for parsing
AnyBridgeMessage = (
    Hello | Ping | Pong | ActionRequest | ActionResult | ApprovalNeeded
    | LeaseGranted | LeaseRevoked | LeaseRequest | Stop | Event
    | AudioChunk | AudioPlayback | AudioPlaybackDone | BargeIn
)


def parse_message(data: dict) -> AnyBridgeMessage:
    """Parse a raw message dict into the correct Pydantic model."""
    msg_type = data.get("type")
    if msg_type == "hello":
        return Hello(**data)
    if msg_type == "ping":
        return Ping(**data)
    if msg_type == "pong":
        return Pong(**data)
    if msg_type == "action_request":
        return ActionRequest(**data)
    if msg_type == "action_result":
        return ActionResult(**data)
    if msg_type == "approval_needed":
        return ApprovalNeeded(**data)
    if msg_type == "lease_request":
        return LeaseRequest(**data)
    if msg_type == "lease_granted":
        return LeaseGranted(**data)
    if msg_type == "lease_revoked":
        return LeaseRevoked(**data)
    if msg_type == "stop":
        return Stop(**data)
    if msg_type == "event":
        return Event(**data)
    if msg_type == "audio_chunk":
        return AudioChunk(**data)
    if msg_type == "audio_playback":
        return AudioPlayback(**data)
    if msg_type == "audio_playback_done":
        return AudioPlaybackDone(**data)
    if msg_type == "barge_in":
        return BargeIn(**data)
    raise ValueError(f"Unknown message type: {msg_type!r}")
