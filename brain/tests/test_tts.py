"""Tests for the text-to-speech module."""

from __future__ import annotations

from jarvis.voice.tts import TTS, TTSResult


def test_tts_init_defaults():
    """TTS initializes with default values."""
    tts = TTS()
    assert tts.sample_rate == 22050
    assert tts.voice_path is None


def test_tts_init_custom():
    """TTS initializes with custom values."""
    from pathlib import Path

    tts = TTS(voice_path="/tmp/voice.onnx", sample_rate=16000)
    assert tts.sample_rate == 16000
    assert tts.voice_path == Path("/tmp/voice.onnx")


def test_tts_no_voice_returns_empty():
    """Without Piper or a voice file, synthesize returns empty audio."""
    tts = TTS()
    result = tts.synthesize("hello world")
    assert isinstance(result, TTSResult)
    assert result.audio_bytes == b""
    assert result.sample_rate == 22050
    assert result.duration_seconds == 0.0


def test_tts_duration_calculation():
    """Duration is computed correctly from PCM16 bytes."""
    tts = TTS()
    # 22050 samples * 2 bytes = 44100 bytes = 1 second at 22050 Hz
    audio = b"\x00\x00" * 22050
    duration = TTS._duration(audio, 22050)
    assert abs(duration - 1.0) < 0.01


def test_tts_to_wav():
    """to_wav wraps PCM16 bytes in a WAV container."""
    tts = TTS()
    wav = tts.to_wav(b"\x00\x00\x01\x00", sample_rate=16000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
