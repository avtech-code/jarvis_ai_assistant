"""Voice pipeline: wake word → STT → orchestrator → TTS → playback.

Connects the voice components into an end-to-end pipeline:
1. Wake word detection activates listening mode
2. Audio chunks are transcribed with STT
3. Transcription is processed by the orchestrator
4. Response is synthesized with TTS
5. Barge-in stops playback when user speaks during TTS output
"""

from __future__ import annotations

from typing import Optional

from .stt import STT, STTResult
from .tts import TTS, TTSResult
from .wakeword import WakewordDetector, WakewordResult
from ..core.orchestrator import Orchestrator


class VoicePipeline:
    """Connects wake word detection, STT, orchestrator, and TTS into a voice pipeline."""

    def __init__(
        self,
        wakeword: WakewordDetector,
        stt: STT,
        orchestrator: Orchestrator,
        tts: TTS,
    ) -> None:
        self.wakeword = wakeword
        self.stt = stt
        self.orchestrator = orchestrator
        self.tts = tts

        self.is_listening = False
        self.is_playing = False
        self.barge_in = False

    def process_wake_word(self, audio_chunk: bytes) -> bool:
        """Check audio chunk for wake word.

        Returns True if wake word detected, which activates listening mode.
        """
        result = self.wakeword.detect(audio_chunk)
        if result.detected:
            self.is_listening = True
            self.barge_in = False
        return result.detected

    async def process_audio(self, audio_chunk: bytes) -> Optional[TTSResult]:
        """Process audio chunk through the full voice pipeline.

        If wake word was previously detected, transcribes the audio with STT,
        sends the transcription to the orchestrator, and synthesizes the
        response with TTS.

        Returns the TTS result if a response was generated, None otherwise.
        """
        if not self.is_listening:
            return None

        # Transcribe audio
        stt_result = self.stt.transcribe(audio_chunk)
        if not stt_result.text or not stt_result.text.strip():
            self.is_listening = False
            return None

        # Process through orchestrator
        answer = await self.orchestrator.handle_request(
            user_request=stt_result.text,
            available_tools=[],
        )

        if not answer or not answer.strip():
            self.is_listening = False
            return None

        # Synthesize response
        tts_result = self.tts.synthesize(answer)
        self.is_playing = True
        self.is_listening = False

        return tts_result

    def handle_barge_in(self) -> None:
        """Called when user speaks during TTS playback.

        Marks barge-in and stops playback.
        """
        self.barge_in = True
        self.is_playing = False

    def reset(self) -> None:
        """Reset pipeline state."""
        self.is_listening = False
        self.is_playing = False
        self.barge_in = False
        self.wakeword.reset()
