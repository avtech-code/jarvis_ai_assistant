"""Text-to-speech via Piper with a downloaded voice file, streaming audio out."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Iterator
import io


@dataclass
class TTSResult:
    """Result of text-to-speech synthesis."""

    audio_bytes: bytes
    sample_rate: int
    duration_seconds: float


class TTS:
    """Text-to-speech using Piper.

    Streams synthesized audio as PCM16 bytes that can be sent to the body
    for playback over the WebSocket bridge.
    """

    def __init__(
        self,
        voice_path: Optional[str | Path] = None,
        sample_rate: int = 22050,
    ) -> None:
        self.voice_path = Path(voice_path) if voice_path else None
        self.sample_rate = sample_rate
        self._piper: Optional[object] = None

    def _load_piper(self) -> None:
        """Lazy-load the Piper TTS library."""
        if self._piper is not None:
            return
        try:
            import piper  # noqa: F401

            self._piper = True  # marker that library is available
        except ImportError:
            self._piper = None

    def synthesize(self, text: str) -> TTSResult:
        """Synthesize text to PCM16 audio bytes.

        Returns a TTSResult with audio bytes, sample rate, and duration.
        If Piper is not installed or no voice file is configured, returns
        empty audio.
        """
        self._load_piper()
        if self._piper is None or self.voice_path is None:
            return TTSResult(
                audio_bytes=b"",
                sample_rate=self.sample_rate,
                duration_seconds=0.0,
            )

        try:
            from piper import PiperVoice

            voice = PiperVoice.load(str(self.voice_path))
            audio_iterator = voice.synthesize(text)

            # Collect audio chunks into one bytes buffer
            audio_chunks = []
            for audio_chunk in audio_iterator:
                # Piper returns AudioChunk objects with audio_int16_bytes attribute
                audio_bytes = audio_chunk.audio_int16_bytes if hasattr(audio_chunk, 'audio_int16_bytes') else audio_chunk
                audio_chunks.append(audio_bytes)

            if audio_chunks:
                combined = b"".join(audio_chunks)
            else:
                combined = b""

            duration = self._duration(combined)
            return TTSResult(
                audio_bytes=self.to_wav(combined, self.sample_rate),
                sample_rate=self.sample_rate,
                duration_seconds=duration,
            )
        except Exception:  # noqa: BLE001
            return TTSResult(
                audio_bytes=b"",
                sample_rate=self.sample_rate,
                duration_seconds=0.0,
            )

    def synthesize_streaming(self, text: str) -> Iterator[bytes]:
        """Synthesize text and yield audio chunks as they become available.

        This allows the body to start playing audio while the rest is still
        being synthesized (streaming TTS).
        """
        self._load_piper()
        if self._piper is None or self.voice_path is None:
            return
        yield from self._synthesize_chunks(text)

    def _synthesize_chunks(self, text: str):
        """Internal generator that yields PCM16 audio chunks."""
        try:
            from piper import PiperVoice

            voice = PiperVoice.load(str(self.voice_path))
            for chunk in voice.synthesize(text):
                yield getattr(chunk, "audio_int16_bytes", chunk)
        except Exception:  # noqa: BLE001
            return

    @staticmethod
    def _duration(audio_bytes: bytes, sample_rate: int = 22050) -> float:
        """Compute duration of PCM16 audio in seconds."""
        bytes_per_sample = 2
        num_samples = len(audio_bytes) // bytes_per_sample
        return num_samples / sample_rate if sample_rate > 0 else 0.0

    @staticmethod
    def to_wav(audio_bytes: bytes, sample_rate: int = 22050) -> bytes:
        """Wrap PCM16 bytes in a WAV container."""
        buffer = io.BytesIO()
        byte_rate = sample_rate * 1 * 2
        block_align = 1 * 2
        data_size = len(audio_bytes)
        chunk_size = 36 + data_size

        buffer.write(b"RIFF")
        buffer.write(chunk_size.to_bytes(4, "little"))
        buffer.write(b"WAVE")
        buffer.write(b"fmt ")
        buffer.write((16).to_bytes(4, "little"))
        buffer.write((1).to_bytes(2, "little"))
        buffer.write((1).to_bytes(2, "little"))
        buffer.write(sample_rate.to_bytes(4, "little"))
        buffer.write(byte_rate.to_bytes(4, "little"))
        buffer.write(block_align.to_bytes(2, "little"))
        buffer.write((16).to_bytes(2, "little"))
        buffer.write(b"data")
        buffer.write(data_size.to_bytes(4, "little"))
        buffer.write(audio_bytes)
        return buffer.getvalue()