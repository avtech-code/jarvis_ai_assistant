"""Tests for brain-side tool permission policy."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jarvis.safety.permissions import (
    Permission,
    PermissionPolicy,
    stricter_wins,
    load_policy,
)


def _write_policy(tmp_path, content: str) -> Path:
    p = Path(tmp_path) / "server_permissions.toml"
    p.write_text(content)
    return p


def test_known_tool_returns_configured_permission():
    """A configured tool returns its default permission."""
    with tempfile.TemporaryDirectory() as tmp:
        policy_path = _write_policy(
            tmp,
            """
            [tools.file_read]
            default = "safe"
            [tools.file_delete]
            default = "needs_approval"
            """,
        )
        policy = PermissionPolicy(policy_path)
        assert policy.check("file_read") == Permission.SAFE
        assert policy.check("file_delete") == Permission.NEEDS_APPROVAL


def test_unknown_tool_defaults_to_ask():
    """Unknown tools default to ask."""
    with tempfile.TemporaryDirectory() as tmp:
        policy_path = _write_policy(tmp, "")
        policy = PermissionPolicy(policy_path)
        assert policy.check("any_unknown_tool") == Permission.ASK


def test_stricter_wins():
    """The stricter of two permissions wins."""
    assert stricter_wins(Permission.SAFE, Permission.ASK) == Permission.ASK
    assert stricter_wins(Permission.ASK, Permission.SAFE) == Permission.ASK
    assert stricter_wins(Permission.ASK, Permission.BLOCKED) == Permission.BLOCKED
    assert stricter_wins(Permission.BLOCKED, Permission.ASK) == Permission.BLOCKED
    assert stricter_wins(Permission.SAFE, Permission.SAFE) == Permission.SAFE


def test_combine_uses_stricter():
    """combine() returns the stricter of policy and another decision."""
    with tempfile.TemporaryDirectory() as tmp:
        policy_path = _write_policy(
            tmp,
            """
            [tools.file_read]
            default = "safe"
            [tools.file_delete]
            default = "safe"
            """,
        )
        policy = PermissionPolicy(policy_path)
        # policy says safe, but caller says blocked -> blocked wins
        assert policy.combine("file_read", Permission.BLOCKED) == Permission.BLOCKED
        # policy says safe, caller says ask -> ask wins
        assert policy.combine("file_read", Permission.ASK) == Permission.ASK
        # policy says safe, caller says safe -> safe
        assert policy.combine("file_read", Permission.SAFE) == Permission.SAFE


def test_missing_policy_file_no_crash():
    """A missing policy file loads empty, all tools default to ask."""
    policy = PermissionPolicy(Path("/nonexistent/path.toml"))
    assert policy.check("any_tool") == Permission.ASK


def test_load_policy_default_path():
    """load_policy() loads the default path without error."""
    policy = load_policy()
    assert isinstance(policy, PermissionPolicy)
    # Unknown tools should default to ask
    assert policy.check("nonexistent_tool") == Permission.ASK
