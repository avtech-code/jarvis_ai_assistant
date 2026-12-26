"""Tests for the Jarvis doctor command."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import os

# Ensure project root is on path for scripts import
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.jarvis_doctor import Doctor


def test_check_display_session_xorg():
    """Xorg session passes the display check."""
    doctor = Doctor()
    with patch.dict(os.environ, {"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}, clear=True):
        doctor.check_display_session()
    assert any(r.name == "Display session" and r.ok for r in doctor.results)


def test_check_display_session_wayland():
    """Wayland session fails the display check."""
    doctor = Doctor()
    with patch.dict(
        os.environ,
        {
            "XDG_SESSION_TYPE": "wayland",
            "WAYLAND_DISPLAY": "wayland-0",
        },
        clear=True,
    ):
        doctor.check_display_session()
    results = [r for r in doctor.results if r.name == "Display session"]
    assert len(results) == 1
    assert not results[0].ok
    assert "Wayland" in results[0].message
    assert results[0].fix is not None


def test_check_gpu_no_nvidia_smi():
    """No nvidia-smi reports no GPU."""
    doctor = Doctor()
    with patch("scripts.jarvis_doctor.shutil.which", return_value=None):
        doctor.check_gpu()
    results = [r for r in doctor.results if r.name == "GPU"]
    assert len(results) == 1
    assert not results[0].ok


def test_check_gpu_with_nvidia():
    """nvidia-smi with GPU info passes."""
    doctor = Doctor()

    class FakeResult:
        returncode = 0
        stdout = "NVIDIA RTX 5050, 8192\n"
        stderr = ""

    with patch("scripts.jarvis_doctor.shutil.which", return_value="/usr/bin/nvidia-smi"):
        with patch("scripts.jarvis_doctor.subprocess.run", return_value=FakeResult()):
            doctor.check_gpu()
    results = [r for r in doctor.results if r.name == "GPU"]
    assert len(results) == 1
    assert results[0].ok
    assert "RTX 5050" in results[0].message


def test_check_ollama_not_installed():
    """Ollama not installed fails."""
    doctor = Doctor()
    with patch("scripts.jarvis_doctor.shutil.which", return_value=None):
        doctor.check_ollama()
    results = [r for r in doctor.results if r.name == "Ollama"]
    assert len(results) == 1
    assert not results[0].ok


def test_check_ollama_with_models():
    """Ollama with models passes."""
    doctor = Doctor()

    class FakeResult:
        returncode = 0
        stdout = "NAME\tID\tSIZE\nllama3.2:1b\tabc123\t1.3 GB\n"
        stderr = ""

    with patch(
        "scripts.jarvis_doctor.shutil.which", return_value="/usr/bin/ollama"
    ):
        with patch("scripts.jarvis_doctor.subprocess.run", return_value=FakeResult()):
            doctor.check_ollama()
    results = [r for r in doctor.results if r.name == "Ollama"]
    assert len(results) == 1
    assert results[0].ok
    assert "llama3.2:1b" in results[0].message


def test_check_bridge_secret_missing():
    """Missing bridge secret fails."""
    doctor = Doctor()
    with patch("pathlib.Path.home", return_value=Path("/nonexistent")):
        doctor.check_bridge_secret()
    results = [r for r in doctor.results if r.name == "Bridge secret"]
    assert len(results) == 1
    assert not results[0].ok


def test_check_bridge_secret_bad_permissions(tmp_path):
    """Bridge secret with bad permissions fails."""
    doctor = Doctor()
    secret_file = tmp_path / ".jarvis" / "data" / "bridge_secret"
    secret_file.parent.mkdir(parents=True)
    secret_file.write_text("secret")
    os.chmod(secret_file, 0o644)

    with patch("pathlib.Path.home", return_value=tmp_path):
        doctor.check_bridge_secret()
    results = [r for r in doctor.results if r.name == "Bridge secret"]
    assert len(results) == 1
    assert not results[0].ok
    assert "permissions" in results[0].message


def test_check_bridge_secret_good_permissions(tmp_path):
    """Bridge secret with good permissions passes."""
    doctor = Doctor()
    secret_file = tmp_path / ".jarvis" / "data" / "bridge_secret"
    secret_file.parent.mkdir(parents=True)
    secret_file.write_text("secret")
    os.chmod(secret_file, 0o600)

    with patch("pathlib.Path.home", return_value=tmp_path):
        doctor.check_bridge_secret()
    results = [r for r in doctor.results if r.name == "Bridge secret"]
    assert len(results) == 1
    assert results[0].ok


def test_run_all_reports_fix_for_failed_checks():
    """run_all includes fix suggestions for failed checks."""
    doctor = Doctor()
    with patch.dict(
        os.environ,
        {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"},
        clear=True,
    ):
        doctor.check_display_session()
    results = [r for r in doctor.results if r.name == "Display session"]
    assert results[0].fix is not None
    assert "Xorg" in results[0].fix
