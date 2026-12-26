"""Tests for system profile and model selection."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from jarvis.system.model_select import ModelTier, select_tier, select_models
from jarvis.system.profile import SystemProfile, get_profile, _detect_gpu


def make_profile(
    gpu_name: str | None = "NVIDIA RTX 5050",
    gpu_vram_gb: float | None = 8.0,
    ram_gb: float = 8.0,
    cpu_cores: int = 8,
) -> SystemProfile:
    return SystemProfile(
        os="Linux",
        cpu_cores=cpu_cores,
        total_ram_gb=ram_gb,
        gpu_name=gpu_name,
        gpu_vram_gb=gpu_vram_gb,
    )


def test_cpu_only_tier():
    """No GPU -> cpu_only tier."""
    profile = make_profile(gpu_name=None, gpu_vram_gb=None)
    tier = select_tier(profile)
    assert tier.name == "cpu_only"
    assert tier.llm == "qwen2.5:0.5b"
    assert tier.whisper_size == "tiny"
    assert tier.max_parallel_model_requests == 1
    assert tier.max_parallel_tasks == 2


def test_low_tier():
    """Effective VRAM under 6 GB -> low tier."""
    profile = make_profile(gpu_vram_gb=6.0)  # 6 * 0.85 = 5.1 -> under 6
    tier = select_tier(profile)
    assert tier.name == "low"
    assert tier.llm == "qwen2.5:1.5b"
    assert tier.max_parallel_model_requests == 2
    assert tier.max_parallel_tasks == 3


def test_mid_tier():
    """Effective VRAM 6-10 GB and 16 GB RAM -> mid tier."""
    profile = make_profile(gpu_vram_gb=8.0, ram_gb=16.0)  # 8 * 0.85 = 6.8 -> 6-10 GB
    tier = select_tier(profile)
    assert tier.name == "mid"
    assert tier.llm == "qwen2.5:7b"
    assert tier.max_parallel_model_requests == 4
    assert tier.max_parallel_tasks == 5


def test_high_tier():
    """Effective VRAM 10-16 GB and 24 GB RAM -> high tier."""
    profile = make_profile(gpu_vram_gb=16.0, ram_gb=24.0)  # 16 * 0.85 = 13.6 -> 10-16 GB
    tier = select_tier(profile)
    assert tier.name == "high"
    assert tier.llm == "qwen2.5:14b"
    assert tier.max_parallel_model_requests == 6
    assert tier.max_parallel_tasks == 8


def test_ultra_tier():
    """Effective VRAM over 20 GB and 32 GB RAM -> ultra tier."""
    profile = make_profile(gpu_vram_gb=24.0, ram_gb=32.0)  # 24 * 0.85 = 20.4 -> over 20 GB
    tier = select_tier(profile)
    assert tier.name == "ultra"
    assert tier.llm == "qwen2.5:72b"
    assert tier.max_parallel_model_requests == 10
    assert tier.max_parallel_tasks == 12


def test_select_models_alias():
    """select_models is an alias for select_tier."""
    profile = make_profile()
    assert select_models(profile) == select_tier(profile)


def test_get_profile_never_crashes():
    """get_profile should always return a valid SystemProfile."""
    profile = get_profile()
    assert isinstance(profile, SystemProfile)
    assert profile.os == "Linux"
    assert profile.cpu_cores >= 1
    assert profile.total_ram_gb >= 0


@patch("jarvis.system.profile.shutil.which", return_value=None)
def test_nvidia_smi_missing_reports_no_gpu(mock_which):
    """When nvidia-smi is missing, GPU fields are None."""
    profile = get_profile()
    assert profile.gpu_name is None
    assert profile.gpu_vram_gb is None


def test_detect_gpu_never_crashes_when_command_fails():
    """_detect_gpu should return (None, None) when nvidia-smi fails."""
    with patch(
        "jarvis.system.profile.subprocess.run",
        side_effect=OSError("command not found"),
    ):
        name, vram = _detect_gpu()
        assert name is None
        assert vram is None


def test_detect_gpu_parses_output():
    """_detect_gpu should parse nvidia-smi CSV output."""
    from unittest.mock import MagicMock

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "NVIDIA RTX 5050, 8192\n"
    with patch(
        "jarvis.system.profile.subprocess.run", return_value=mock_result
    ):
        with patch("jarvis.system.profile.shutil.which", return_value="/usr/bin/nvidia-smi"):
            name, vram = _detect_gpu()
            assert name == "NVIDIA RTX 5050"
            assert vram == 8.0
