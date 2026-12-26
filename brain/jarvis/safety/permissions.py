"""Load server_permissions.toml and return safe, ask, or blocked for a tool."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
import tomllib


class Permission(Enum):
    SAFE = "safe"
    ASK = "ask"
    BLOCKED = "blocked"
    NEEDS_APPROVAL = "needs_approval"

    def __str__(self) -> str:
        return self.value

    def is_stricter_than(self, other: "Permission") -> bool:
        """Return True if self is stricter than other."""
        order = {
            Permission.SAFE: 0,
            Permission.ASK: 1,
            Permission.NEEDS_APPROVAL: 2,
            Permission.BLOCKED: 3,
        }
        return order[self] > order[other]


def stricter_wins(a: Permission, b: Permission) -> Permission:
    """Return the stricter of two permission decisions."""
    return a if a.is_stricter_than(b) else b


class PermissionPolicy:
    """Loads a TOML policy file and answers permission queries for tools."""

    def __init__(self, policy_path: str | Path) -> None:
        self.policy_path = Path(policy_path)
        self._rules: dict[str, Permission] = {}
        self._load()

    def _load(self) -> None:
        if not self.policy_path.exists():
            return
        with self.policy_path.open("rb") as f:
            data = tomllib.load(f)
        tools = data.get("tools", {})
        for name, rule in tools.items():
            default = rule.get("default", "ask")
            self._rules[name] = Permission(default)

    def check(self, tool_name: str) -> Permission:
        """Return safe, ask, or blocked for a tool. Unknown tools default to ask."""
        return self._rules.get(tool_name, Permission.ASK)

    def combine(self, tool_name: str, other: Permission) -> Permission:
        """Return the stricter of the policy decision and another decision."""
        return stricter_wins(self.check(tool_name), other)


_PERMISSIONS_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_DEFAULT_PERMISSIONS_PATH = _PERMISSIONS_ROOT / "config" / "server_permissions.toml"


def load_policy(path: str | Path = _DEFAULT_PERMISSIONS_PATH) -> PermissionPolicy:
    """Load the brain-side tool permission policy.

    The default path is resolved relative to the project root, not the
    current working directory, so it works from any directory.
    """
    policy_path = Path(path)
    if not policy_path.is_absolute():
        policy_path = _PERMISSIONS_ROOT / policy_path
    return PermissionPolicy(policy_path)
