"""Tests for the wake word detection module."""

from __future__ import annotations

from jarvis.voice.wakeword import WakewordDetector, WakewordResult


def test_wakeword_init_defaults():
    """WakewordDetector initializes with default values."""
    wwd = WakewordDetector()
    assert wwd.wake_word == "hey jarvis"
    assert wwd.threshold == 0.5
    assert wwd.sample_rate == 16000


def test_wakeword_init_custom():
    """WakewordDetector initializes with custom values."""
    detected = []
    wwd = WakewordDetector(
        wake_word="jarvis",
        threshold=0.7,
        sample_rate=8000,
        on_detected=lambda: detected.append(True),
    )
    assert wwd.wake_word == "jarvis"
    assert wwd.threshold == 0.7
    assert wwd.sample_rate == 8000


def test_wakeword_no_model_returns_false():
    """Without openWakeWord installed, detect returns no detection."""
    wwd = WakewordDetector()
    result = wwd.detect(b"\x00\x00" * 100)
    assert isinstance(result, WakewordResult)
    assert result.detected is False
    assert result.wake_word == "hey jarvis"
    assert result.confidence == 0.0


def test_wakeword_available_wake_words():
    """available_wake_words returns common options."""
    words = WakewordDetector.available_wake_words()
    assert "hey jarvis" in words
    assert "jarvis" in words


def test_wakeword_result_dataclass():
    """WakewordResult is a proper dataclass."""
    result = WakewordResult(
        detected=True,
        wake_word="hey jarvis",
        confidence=0.9,
        timestamp_seconds=1.5,
    )
    assert result.detected is True
    assert result.confidence == 0.9
    assert result.timestamp_seconds == 1.5
