"""Run generated code in a container with no network and no secrets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import subprocess
import tempfile


@dataclass
class ExecutionResult:
    """Result of running code in the sandboxed container."""

    ok: bool
    output: str = ""
    error: str = ""
    status: str = ""  # "ok", "denied", "timeout", "error"


class CodeRunner:
    """Executes code in a container with no network and no secrets.

    Security properties:
    - No network access (container runs with --network=none)
    - No secret environment variables
    - No filesystem access outside /tmp workspace
    - Resource limits (memory, CPU, timeout)
    - Non-root user
    - No capabilities

    Never falls back to running on the host. If container runtime is not
    available, raises NotImplementedError.
    """

    # Secrets that must never be exposed to executed code
    SECRET_ENV_VARS = {
        "SECRET_KEY",
        "API_KEY",
        "PASSWORD",
        "TOKEN",
        "CREDENTIALS",
        "JARVIS_BRIDGE_TOKEN",
        "OLLAMA_HOST",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "GITHUB_TOKEN",
    }

    # Network-related Python modules that are blocked
    BLOCKED_MODULES = {
        "socket",
        "urllib",
        "urllib2",
        "http",
        "httpx",
        "requests",
        "ftplib",
        "smtplib",
        "poplib",
        "imaplib",
        "xmlrpc",
        "websocket",
        "aiohttp",
        "tornado",
    }

    # Dangerous Python builtins/functions
    BLOCKED_BUILTINS = {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
    }

    def __init__(self, default_timeout_seconds: int = 30) -> None:
        self.default_timeout_seconds = default_timeout_seconds

    def run(
        self,
        code: str,
        language: str = "python",
        timeout_seconds: int | None = None,
    ) -> ExecutionResult:
        """Run code in a containerized container.

        Args:
            code: Source code to execute.
            language: Programming language (currently only "python" supported).
            timeout_seconds: Max seconds before killing the process.

        Returns:
            ExecutionResult with ok, output, error, and status fields.
        """
        if language != "python":
            return ExecutionResult(
                ok=False,
                error=f"Unsupported language: {language}",
                status="error",
            )

        # Pre-scan code for forbidden constructs (defense in depth)
        scan_result = self._scan_code(code)
        if not scan_result.ok:
            return scan_result

        timeout = timeout_seconds or self.default_timeout_seconds

        # Run in container - NEVER fall back to host execution
        return self._run_in_container(code, timeout)

    def _scan_code(self, code: str) -> ExecutionResult:
        """Static analysis to reject obviously dangerous code."""
        lower = code.lower()

        # Check for network-related imports
        for module in self.BLOCKED_MODULES:
            patterns = [f"import {module}", f"from {module}"]
            for pattern in patterns:
                if pattern in lower:
                    return ExecutionResult(
                        ok=False,
                        error=f"Network access blocked: module '{module}' is not allowed",
                        status="denied",
                    )

        # Check for dangerous builtins
        for builtin in self.BLOCKED_BUILTINS:
            # Check for builtin( or builtin space or builtin=
            patterns = [f"{builtin}(", f"{builtin} ", f"{builtin}="]
            for pattern in patterns:
                if pattern in lower:
                    return ExecutionResult(
                        ok=False,
                        error=f"Blocked builtin: {builtin}",
                        status="denied",
                    )

        # Check for environment variable access
        env_patterns = ["os.environ", "os.getenv", "os.getenvb"]
        for pattern in env_patterns:
            if pattern in lower:
                return ExecutionResult(
                    ok=False,
                    error=f"Secret access blocked: environment variable {pattern} is not allowed",
                    status="denied",
                )

        # Check for subprocess/exec
        for dangerous in ["subprocess", "os.system", "os.exec", "os.spawn"]:
            if dangerous in lower:
                return ExecutionResult(
                    ok=False,
                    error=f"Blocked: {dangerous}",
                    status="denied",
                )

        return ExecutionResult(ok=True, status="ok")

    def _run_in_container(
        self, code: str, timeout: int
    ) -> ExecutionResult:
        """Run code in a Docker/Podman container with no network and no secrets.

        Never falls back to running on the host. If container runtime is not
        available, returns an error.
        """
        container_cmd = shutil.which("podman") or shutil.which("docker")
        if not container_cmd:
            return ExecutionResult(
                ok=False,
                error="Container runtime (podman/docker) not available. Cannot run generated code safely.",
                status="denied",
            )

        with tempfile.TemporaryDirectory(prefix="jarvis_run_") as tmpdir:
            code_file = Path(tmpdir) / "run.py"
            code_file.write_text(code)

            # Build container command
            cmd = [
                container_cmd,
                "run",
                "--rm",
                "--read-only",
                "--network=none",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--memory=128m",
                "--cpus=0.5",
                "--user=1000:1000",
                "-v",
                f"{tmpdir}:/tmp/work:ro",
                "python:3.11-slim",
                "python",
                "/tmp/work/run.py",
            ]

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    env={},  # Empty environment - no secrets
                )
                if proc.returncode == 0:
                    return ExecutionResult(
                        ok=True,
                        output=proc.stdout,
                        status="ok",
                    )
                else:
                    return ExecutionResult(
                        ok=False,
                        error=proc.stderr or f"Exit code {proc.returncode}",
                        status="error",
                    )
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    ok=False,
                    error="Execution timed out",
                    status="timeout",
                )
            except Exception as exc:  # noqa: BLE001
                return ExecutionResult(
                    ok=False,
                    error=str(exc),
                    status="error",
                )