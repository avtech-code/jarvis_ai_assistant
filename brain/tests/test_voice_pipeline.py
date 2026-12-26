"""Tests for the voice pipeline: wake word → STT → orchestrator → TTS → playback.

All tests use fakes — no real models are downloaded.
"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from jarvis.voice.stt import STT, STTResult
from jarvis.voice.tts import TTS, TTSResult
from jarvis.voice.wakeword import WakewordDetector, WakewordResult
from jarvis.core.orchestrator import Orchestrator
from jarvis.agents.base import AgentBase, AgentResult
from jarvis.llm.base import LLMProvider, Message, ChatResponse
from jarvis.safety.permissions import Permission, PermissionPolicy
from jarvis.safety.sandbox import Sandbox
from jarvis.memory.short_term import ShortTermMemory
from jarvis.voice.pipeline import VoicePipeline


class FakeSTT:
    """Fake STT that returns scripted transcriptions."""

    def __init__(self, transcriptions: list[str]) -> None:
        self.transcriptions = list(transcriptions)
        self.index = 0

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> STTResult:
        text = (
            self.transcriptions[self.index]
            if self.index < len(self.transcriptions)
            else ""
        )
        self.index += 1
        return STTResult(text=text, language="en", duration_seconds=1.0)


class FakeTTS:
    """Fake TTS that records synthesized text."""

    def __init__(self) -> None:
        self.synthesized_texts: list[str] = []

    def synthesize(self, text: str) -> TTSResult:
        self.synthesized_texts.append(text)
        return TTSResult(
            audio_bytes=b"fake_audio",
            sample_rate=22050,
            duration_seconds=1.0,
        )


class FakeWakeword:
    """Fake wake word detector that returns scripted detections."""

    def __init__(self, detections: list[bool]) -> None:
        self.detections = list(detections)
        self.index = 0

    def detect(self, audio_chunk: bytes) -> WakewordResult:
        detected = (
            self.detections[self.index]
            if self.index < len(self.detections)
            else False
        )
        self.index += 1
        return WakewordResult(
            detected=detected,
            wake_word="hey jarvis",
            confidence=0.9 if detected else 0.1,
            timestamp_seconds=0.0,
        )


class FakeLLM(LLMProvider):
    """Fake LLM that returns scripted responses."""

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self._index = 0
        self.calls = 0

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
        stream: bool = False,
    ):
        self.calls += 1
        if self._index < len(self._responses):
            resp = self._responses[self._index]
            self._index += 1
            return resp
        return ChatResponse(text="I don't know what to say.")


def _make_policy() -> PermissionPolicy:
    policy = PermissionPolicy.__new__(PermissionPolicy)
    policy._rules = {}
    for tool in ("file_list", "file_read", "file_write", "file_delete"):
        policy._rules[tool] = Permission.SAFE
    return policy


async def test_voice_pipeline_wake_word_triggers_stt():
    """Wake word detection triggers STT → orchestrator → TTS via VoicePipeline."""
    fake_stt = FakeSTT(["what time is it"])
    fake_tts = FakeTTS()
    fake_wakeword = FakeWakeword([True])

    fake_llm = FakeLLM([
        ChatResponse(text="The time is 3:15 PM"),
        ChatResponse(text="The time is 3:15 PM"),
    ])
    policy = _make_policy()
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        agent = AgentBase(llm=fake_llm, policy=policy, tools={}, step_limit=5)
        orchestrator = Orchestrator(
            agent=agent,
            short_term=ShortTermMemory(),
            long_term=None,
            extractor=None,
            embeddings=None,
        )

        pipeline = VoicePipeline(
            wakeword=fake_wakeword,
            stt=fake_stt,
            orchestrator=orchestrator,
            tts=fake_tts,
        )

        # Simulate the voice pipeline
        audio_chunk = b"\x00\x00" * 100
        ww_result = pipeline.process_wake_word(audio_chunk)
        assert ww_result

        result = await pipeline.process_audio(audio_chunk)
        assert result is not None
        assert fake_tts.synthesized_texts == ["The time is 3:15 PM"]
        assert result.audio_bytes == b"fake_audio"


async def test_voice_pipeline_no_wake_word_no_transcription():
    """Without wake word detection, no STT or orchestrator call happens."""
    fake_stt = FakeSTT(["ignored"])
    fake_tts = FakeTTS()
    fake_wakeword = FakeWakeword([False])

    fake_llm = FakeLLM([])
    policy = _make_policy()
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        agent = AgentBase(llm=fake_llm, policy=policy, tools={}, step_limit=5)
        orchestrator = Orchestrator(
            agent=agent,
            short_term=ShortTermMemory(),
            long_term=None,
            extractor=None,
            embeddings=None,
        )

        pipeline = VoicePipeline(
            wakeword=fake_wakeword,
            stt=fake_stt,
            orchestrator=orchestrator,
            tts=fake_tts,
        )

        audio_chunk = b"\x00\x00" * 100
        ww_result = pipeline.process_wake_word(audio_chunk)
        assert not ww_result

        result = await pipeline.process_audio(audio_chunk)
        assert result is None
        assert fake_stt.index == 0
        assert fake_tts.synthesized_texts == []


async def test_voice_pipeline_barge_in_stops_playback():
    """Barge-in stops TTS playback."""
    fake_stt = FakeSTT(["hello"])
    fake_tts = FakeTTS()
    fake_wakeword = FakeWakeword([True])

    fake_llm = FakeLLM([ChatResponse(text="Hello there!")])
    policy = _make_policy()
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Sandbox(tmp)
        agent = AgentBase(llm=fake_llm, policy=policy, tools={}, step_limit=5)
        orchestrator = Orchestrator(
            agent=agent,
            short_term=ShortTermMemory(),
            long_term=None,
            extractor=None,
            embeddings=None,
        )

        pipeline = VoicePipeline(
            wakeword=fake_wakeword,
            stt=fake_stt,
            orchestrator=orchestrator,
            tts=fake_tts,
        )

        # Normal flow
        pipeline.process_wake_word(b"\x00\x00" * 100)
        result = await pipeline.process_audio(b"\x00\x00" * 100)
        assert result is not None
        assert pipeline.is_playing

        # Barge-in
        pipeline.handle_barge_in()
        assert pipeline.barge_in
        assert not pipeline.is_playing


def test_wakeword_detection_with_confidence():
    """Wake word detection returns confidence scores."""
    wwd = WakewordDetector()
    result = wwd.detect(b"\x00\x00" * 100)
    assert isinstance(result, WakewordResult)
    assert result.detected is False
    assert result.confidence == 0.0


def test_stt_tamil_language():
    """STT accepts Tamil language setting."""
    stt = STT(model_size="tiny", language="ta")
    result = stt.transcribe(b"\x00\x00" * 100, sample_rate=16000)
    assert result.language == "ta"


def test_tts_synthesize_returns_audio():
    """TTS synthesize returns audio bytes and duration."""
    tts = TTS()
    result = tts.synthesize("hello world")
    assert isinstance(result, TTSResult)
    assert result.sample_rate == 22050
    assert result.duration_seconds == 0.0  # empty audio without Piper
