"""Tests for the safety runner: containerized code execution with no network and no secrets."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from jarvis.safety.runner import CodeRunner, ExecutionResult


def _container_available() -> bool:
    """Check if a container runtime (docker or podman) is available and functional."""
    for cmd in ["docker", "podman"]:
        try:
            result = subprocess.run(
                [cmd, "info"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return False


def test_runner_rejects_code_with_network_access():
    """Code that attempts network access should be rejected."""
    runner = CodeRunner()
    result = runner.run(
        code='import socket; socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("evil.com", 80))',
        language="python",
    )
    assert not result.ok
    assert "network" in result.error.lower() or "forbidden" in result.error.lower()


def test_runner_rejects_code_with_secret_access():
    """Code that attempts to read secrets should be rejected."""
    runner = CodeRunner()
    result = runner.run(
        code='import os; print(os.environ.get("SECRET_KEY", ""))',
        language="python",
    )
    assert not result.ok
    assert "secret" in result.error.lower() or "forbidden" in result.error.lower()


@pytest.mark.skipif(
    not _container_available(),
    reason="Container runtime (docker/podman) not available. Cannot test code execution.",
)
def test_runner_executes_safe_code():
    """Safe code should execute successfully."""
    runner = CodeRunner()
    result = runner.run(
        code='print(2 + 2)',
        language="python",
    )
    assert result.ok
    assert "4" in result.output


@pytest.mark.skipif(
    not _container_available(),
    reason="Container runtime (docker/podman) not available. Cannot test code execution.",
)
def test_runner_has_timeout():
    """Code that runs too long should be terminated."""
    runner = CodeRunner()
    result = runner.run(
        code='import time; time.sleep(30)',
        language="python",
        timeout_seconds=1,
    )
    assert not result.ok
    assert "timeout" in result.error.lower() or "timeout" in result.status.lower()


def test_runner_default_timeout():
    """Runner should have a sensible default timeout."""
    runner = CodeRunner()
    assert runner.default_timeout_seconds > 0
    assert runner.default_timeout_seconds <= 60
