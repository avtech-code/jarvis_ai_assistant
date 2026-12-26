"""Tests for the speech-to-text module."""

from __future__ import annotations

from jarvis.voice.stt import STT, STTResult


def test_stt_init_defaults():
    """STT initializes with default values."""
    stt = STT()
    assert stt.model_size == "tiny"
    assert stt.device == "cpu"
    assert stt.compute_type == "float32"
    assert stt.language is None


def test_stt_init_custom():
    """STT initializes with custom values."""
    stt = STT(model_size="base", device="cuda", language="ta")
    assert stt.model_size == "base"
    assert stt.device == "cuda"
    assert stt.language == "ta"


def test_stt_no_model_returns_empty():
    """Without faster-whisper installed, transcribe returns empty result."""
    stt = STT(model_size="tiny")
    result = stt.transcribe(b"\x00\x00\x00\x00", sample_rate=16000)
    assert isinstance(result, STTResult)
    assert result.text == ""
    assert result.duration_seconds >= 0.0


def test_stt_duration_calculation():
    """Duration is computed correctly from PCM16 bytes."""
    stt = STT()
    # 16000 samples * 2 bytes = 32000 bytes = 1 second at 16kHz
    audio = b"\x00\x00" * 16000
    result = stt.transcribe(audio, sample_rate=16000)
    assert abs(result.duration_seconds - 1.0) < 0.01


def test_stt_available_model_sizes():
    """available_model_sizes returns the standard sizes in order."""
    sizes = STT.available_model_sizes()
    assert sizes == ["tiny", "base", "small", "medium", "large-v3"]


def test_stt_tamil_language():
    """Tamil language setting is accepted."""
    stt = STT(model_size="tiny", language="ta")
    result = stt.transcribe(b"\x00\x00" * 100, sample_rate=16000)
    assert result.language == "ta"
