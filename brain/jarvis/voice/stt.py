"""Speech-to-text via faster-whisper, model size from hardware tier."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import io


@dataclass
class STTResult:
    """Result of speech-to-text transcription."""

    text: str
    language: str
    duration_seconds: float


class STT:
    """Speech-to-text using faster-whisper.

    Model size is chosen from the hardware tier (tiny/base/small/medium/large-v3).
    Language comes from settings (supports Tamil and other languages).
    """

    def __init__(
        self,
        model_size: str = "tiny",
        device: str = "cpu",
        compute_type: str = "float32",
        language: Optional[str] = None,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._model: Optional[object] = None

    def _load_model(self) -> None:
        """Lazy-load the faster-whisper model."""
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as exc:  # noqa: BLE001 - not installed, or model download failed
            print(f"Speech-to-text unavailable: {exc}")
            self._model = None

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> STTResult:
        """Transcribe PCM16 audio bytes to text.

        Returns an STTResult with the transcribed text, detected language,
        and audio duration. If the model is not available, returns empty text.
        """
        self._load_model()
        if self._model is None:
            return STTResult(
                text="",
                language=self.language or "unknown",
                duration_seconds=self._duration(audio_bytes, sample_rate),
            )

        # Write bytes to a WAV buffer for faster-whisper
        wav_buffer = self._pcm_to_wav(audio_bytes, sample_rate)
        wav_buffer.seek(0)

        try:
            segments, info = self._model.transcribe(
                wav_buffer,
                language=self.language,
                vad_filter=True,
            )

            text = "".join(segment.text for segment in segments)
            language = info.language or self.language or "unknown"
            duration = self._duration(audio_bytes, sample_rate)

            return STTResult(text=text.strip(), language=language, duration_seconds=duration)
        except Exception:  # noqa: BLE001
            # Model or audio library incompatibility; return empty result gracefully
            return STTResult(
                text="",
                language=self.language or "unknown",
                duration_seconds=self._duration(audio_bytes, sample_rate),
            )

    def _pcm_to_wav(self, pcm_bytes: bytes, sample_rate: int) -> io.BytesIO:
        """Convert raw PCM16 bytes to a WAV in-memory buffer."""
        buffer = io.BytesIO()
        # Build a minimal WAV header manually to avoid wave.open compatibility issues
        byte_rate = sample_rate * 1 * 2  # sample_rate * channels * bytes_per_sample
        block_align = 1 * 2  # channels * bytes_per_sample
        data_size = len(pcm_bytes)
        chunk_size = 36 + data_size

        buffer.write(b"RIFF")
        buffer.write(chunk_size.to_bytes(4, "little"))
        buffer.write(b"WAVE")
        buffer.write(b"fmt ")
        buffer.write((16).to_bytes(4, "little"))  # subchunk size
        buffer.write((1).to_bytes(2, "little"))  # format = PCM
        buffer.write((1).to_bytes(2, "little"))  # channels
        buffer.write(sample_rate.to_bytes(4, "little"))
        buffer.write(byte_rate.to_bytes(4, "little"))
        buffer.write(block_align.to_bytes(2, "little"))
        buffer.write((16).to_bytes(2, "little"))  # bits per sample
        buffer.write(b"data")
        buffer.write(data_size.to_bytes(4, "little"))
        buffer.write(pcm_bytes)
        buffer.seek(0)
        return buffer

    @staticmethod
    def _duration(audio_bytes: bytes, sample_rate: int) -> float:
        """Compute duration of PCM16 audio in seconds."""
        bytes_per_sample = 2
        num_samples = len(audio_bytes) // bytes_per_sample
        return num_samples / sample_rate if sample_rate > 0 else 0.0

    @staticmethod
    def available_model_sizes() -> list[str]:
        """Return the faster-whisper model sizes in order from smallest to largest."""
        return ["tiny", "base", "small", "medium", "large-v3"]