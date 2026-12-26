"""Wake word detection via openWakeWord for 'Hey Jarvis'."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Callable


@dataclass
class WakewordResult:
    """Result of wake word detection."""

    detected: bool
    wake_word: str
    confidence: float
    timestamp_seconds: float


class WakewordDetector:
    """Wake word detection using openWakeWord.

    Listens for "Hey Jarvis" in audio chunks. When detected, triggers the
    brain to start processing a voice command.
    """

    def __init__(
        self,
        wake_word: str = "hey jarvis",
        model_path: Optional[str] = None,
        threshold: float = 0.5,
        sample_rate: int = 16000,
        on_detected: Optional[Callable[[], None]] = None,
    ) -> None:
        self.wake_word = wake_word
        self.model_path = model_path
        self.threshold = threshold
        self.sample_rate = sample_rate
        self.on_detected = on_detected
        self._model: Optional[object] = None
        self._stream: Optional[object] = None

    def _load_model(self) -> None:
        """Lazy-load the openWakeWord model."""
        if self._model is not None:
            return
        try:
            from openwakeword import Model

            self._model = Model(
                wakeword_models=[self.model_path] if self.model_path else [],
            )
        except Exception as exc:  # noqa: BLE001 - missing package or model files
            print(f"Wake word unavailable: {exc}")
            self._model = None

    def detect(self, audio_chunk: bytes) -> WakewordResult:
        """Check if the wake word is present in an audio chunk.

        audio_chunk should be PCM16 bytes at sample_rate.
        Returns a WakewordResult.
        """
        import time

        start = time.time()

        self._load_model()
        if self._model is None:
            return WakewordResult(
                detected=False,
                wake_word=self.wake_word,
                confidence=0.0,
                timestamp_seconds=time.time() - start,
            )

        try:
            # openWakeWord expects 16-bit PCM samples
            import numpy as np

            samples = np.frombuffer(audio_chunk[: len(audio_chunk) // 2 * 2], dtype="<i2")

            prediction = self._model.predict(samples)

            # openWakeWord returns a dict of wake_word -> confidence scores
            confidence = 0.0
            for key, value in prediction.items():
                if self.wake_word.lower().replace(" ", "_") in key.lower().replace(" ", "_"):
                    confidence = float(value)
                    break

            detected = confidence >= self.threshold

            if detected and self.on_detected is not None:
                self.on_detected()

            return WakewordResult(
                detected=detected,
                wake_word=self.wake_word,
                confidence=confidence,
                timestamp_seconds=time.time() - start,
            )
        except Exception:  # noqa: BLE001
            return WakewordResult(
                detected=False,
                wake_word=self.wake_word,
                confidence=0.0,
                timestamp_seconds=time.time() - start,
            )

    def reset(self) -> None:
        """Reset the wake word detection state."""
        self._model = None

    @staticmethod
    def available_wake_words() -> list[str]:
        """Return common wake word options."""
        return ["hey jarvis", "jarvis", "ok jarvis"]