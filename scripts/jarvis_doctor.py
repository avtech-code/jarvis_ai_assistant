#!/usr/bin/env python3
"""Jarvis doctor command: checks system health and reports issues in plain words.

Checks:
- Display session (Xorg required for desktop control)
- Microphone availability
- Speaker/audio output availability
- GPU and VRAM
- Ollama availability and models
- Bridge secret configuration
- Workspace directory

Usage: jarvis-doctor
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import subprocess
import sys


@dataclass
class CheckResult:
    name: str
    ok: bool
    message: str
    fix: str | None = None


class Doctor:
    """Runs system health checks for Jarvis."""

    def __init__(self) -> None:
        self.results: list[CheckResult] = []

    def check(self, name: str, ok: bool, message: str, fix: str | None = None) -> None:
        self.results.append(CheckResult(name=name, ok=ok, message=message, fix=fix))

    def _run(self, cmd: list[str]) -> tuple[int, str, str]:
        """Run a command and return (returncode, stdout, stderr)."""
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return proc.returncode, proc.stdout, proc.stderr
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return -1, "", str(exc)

    def check_display_session(self) -> None:
        """Check that we're on an Xorg session (required for desktop control)."""
        session_type = os.environ.get("XDG_SESSION_TYPE", "")
        wayland_display = os.environ.get("WAYLAND_DISPLAY", "")
        x11_display = os.environ.get("DISPLAY", "")

        if wayland_display and session_type == "wayland":
            self.check(
                "Display session",
                False,
                "Wayland session detected. Jarvis desktop control requires Xorg.",
                "Log out and log back in selecting 'Xorg' or 'X11' at the login screen.",
            )
        elif not x11_display:
            self.check(
                "Display session",
                False,
                "No DISPLAY environment variable set.",
                "Start an Xorg session or export DISPLAY=:0",
            )
        else:
            self.check(
                "Display session",
                True,
                f"Xorg session active (DISPLAY={x11_display})",
            )

    def check_microphone(self) -> None:
        """Check microphone availability."""
        # Check if ALSA input devices exist
        asound_path = Path("/proc/asound/cards")
        if asound_path.exists():
            try:
                content = asound_path.read_text()
                # Look for input-capable devices
                if "capture" in content.lower() or "input" in content.lower():
                    self.check("Microphone", True, "ALSA input device detected")
                    return
            except OSError:
                pass

        # Check arecord
        code, stdout, _ = self._run(["arecord", "-l"])
        if code == 0 and "card" in stdout.lower():
            self.check("Microphone", True, "Audio input device available via arecord")
        else:
            self.check(
                "Microphone",
                False,
                "No microphone detected.",
                "Connect a microphone and ensure ALSA/PulseAudio is configured.",
            )

    def check_speaker(self) -> None:
        """Check speaker/audio output availability."""
        code, stdout, _ = self._run(["aplay", "-l"])
        if code == 0 and "card" in stdout.lower():
            self.check("Speaker", True, "Audio output device available via aplay")
        else:
            self.check(
                "Speaker",
                False,
                "No speaker/audio output detected.",
                "Connect speakers or headphones and ensure ALSA/PulseAudio is configured.",
            )

    def check_gpu(self) -> None:
        """Check GPU and VRAM."""
        nvidia_smi = shutil.which("nvidia-smi")
        if not nvidia_smi:
            self.check(
                "GPU",
                False,
                "No NVIDIA GPU detected (nvidia-smi not found).",
                "Jarvis will run on CPU only; model performance will be slower.",
            )
            return

        code, stdout, _ = self._run(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
        )
        if code != 0 or not stdout.strip():
            self.check(
                "GPU",
                False,
                "nvidia-smi exists but failed to query GPU.",
                "Ensure NVIDIA drivers are installed and loaded.",
            )
            return

        line = stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        gpu_name = parts[0] if len(parts) > 0 else "unknown"
        vram_mb = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        vram_gb = round(vram_mb / 1024, 1)

        self.check(
            "GPU",
            True,
            f"{gpu_name} with {vram_gb} GB VRAM",
        )

    def check_ollama(self) -> None:
        """Check Ollama availability and models."""
        ollama = shutil.which("ollama")
        if not ollama:
            self.check(
                "Ollama",
                False,
                "Ollama not installed.",
                "Install Ollama from https://ollama.com",
            )
            return

        code, stdout, _ = self._run(["ollama", "list"])
        if code != 0:
            self.check(
                "Ollama",
                False,
                "Ollama installed but not responding.",
                "Start Ollama service: systemctl --user start ollama",
            )
            return

        models = []
        for line in stdout.strip().splitlines()[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])

        if not models:
            self.check(
                "Ollama",
                False,
                "Ollama running but no models installed.",
                "Run first_run.py to pull models for your hardware tier.",
            )
        else:
            self.check(
                "Ollama",
                True,
                f"Running with {len(models)} model(s): {', '.join(models)}",
            )

    def check_bridge_secret(self) -> None:
        """Check that the bridge secret exists and has correct permissions."""
        secret_file = Path.home() / ".jarvis" / "data" / "bridge_secret"
        if not secret_file.exists():
            self.check(
                "Bridge secret",
                False,
                "Bridge secret not found at ~/.jarvis/data/bridge_secret",
                "Run the Jarvis installer or create the secret manually with owner-only permissions.",
            )
            return

        mode = os.stat(secret_file).st_mode & 0o777
        if mode & 0o077:
            self.check(
                "Bridge secret",
                False,
                f"Bridge secret has overly permissive permissions ({oct(mode)}).",
                "Run: chmod 600 ~/.jarvis/data/bridge_secret",
            )
        else:
            self.check("Bridge secret", True, "Exists with owner-only permissions")

    def check_workspace(self) -> None:
        """Check that the workspace directory exists."""
        workspace = Path.home() / ".jarvis" / "workspace"
        if not workspace.exists():
            self.check(
                "Workspace",
                False,
                f"Workspace directory not found: {workspace}",
                "The workspace will be created on first run.",
            )
        else:
            self.check("Workspace", True, f"Exists at {workspace}")

    def check_python_brain(self) -> None:
        """Check that the Python brain can start."""
        brain_main = Path(__file__).resolve().parent.parent / "brain" / "jarvis" / "main.py"
        if not brain_main.exists():
            # Installed location
            brain_main = Path("/usr/local/lib/jarvis/brain/jarvis/main.py")

        if brain_main.exists():
            self.check("Python brain", True, f"Found at {brain_main}")
        else:
            self.check(
                "Python brain",
                False,
                "Python brain not found.",
                "Reinstall Jarvis or run from the source directory.",
            )

    def check_rust_body(self) -> None:
        """Check that the Rust body binary exists."""
        body_bin = Path("/usr/local/bin/jarvis-body")
        if not body_bin.exists():
            body_bin = Path(__file__).resolve().parent.parent / "body" / "target" / "release" / "jarvis-body"

        if body_bin.exists():
            self.check("Rust body", True, f"Found at {body_bin}")
        else:
            self.check(
                "Rust body",
                False,
                "Rust body binary not found.",
                "Reinstall Jarvis or build with cargo build --release.",
            )

    def run_all(self) -> bool:
        """Run all checks and print results. Returns True if all passed."""
        checks = [
            self.check_display_session,
            self.check_microphone,
            self.check_speaker,
            self.check_gpu,
            self.check_ollama,
            self.check_bridge_secret,
            self.check_workspace,
            self.check_python_brain,
            self.check_rust_body,
        ]

        print("=" * 60)
        print("Jarvis Doctor - System Health Check")
        print("=" * 60)
        print()

        for check in checks:
            check()

        all_ok = all(r.ok for r in self.results)
        print()
        print("=" * 60)
        if all_ok:
            print("All checks passed. Jarvis is ready to run.")
        else:
            failed = [r for r in self.results if not r.ok]
            print(f"{len(failed)} issue(s) found:")
            for r in failed:
                print(f"  - {r.name}: {r.message}")
                if r.fix:
                    print(f"    Fix: {r.fix}")
        print("=" * 60)

        return all_ok


def main() -> None:
    """Run the doctor check."""
    doctor = Doctor()
    success = doctor.run_all()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
