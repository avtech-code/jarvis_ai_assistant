"""Recent conversation turns in RAM with a size limit and summarising of old turns."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Turn:
    """A single conversation turn."""

    role: str  # "user" or "assistant"
    content: str


class ShortTermMemory:
    """Holds recent conversation turns in memory with a size limit.

    When the limit is exceeded, older turns are summarised into a single
    summary turn to keep context within bounds.
    """

    def __init__(self, max_turns: int = 20) -> None:
        self.max_turns = max_turns
        self._turns: list[Turn] = []
        self._summary: Optional[str] = None

    def add(self, role: str, content: str) -> None:
        """Add a turn, summarising older ones if over the limit."""
        self._turns.append(Turn(role=role, content=content))
        self._maybe_summarise()

    def _maybe_summarise(self) -> None:
        """If over the limit, summarise all but the most recent turns."""
        if len(self._turns) <= self.max_turns:
            return

        # Keep the most recent half, summarise the rest
        keep = max(1, self.max_turns // 2)
        older = self._turns[:-keep]
        newer = self._turns[-keep:]

        if older:
            summary_parts = [f"{t.role}: {t.content[:80]}" for t in older]
            self._summary = (
                f"Earlier conversation summary: " + "; ".join(summary_parts)
            )

        self._turns = newer

    def get_context(self) -> str:
        """Return the conversation context as a string for injection into prompts."""
        parts: list[str] = []
        if self._summary:
            parts.append(self._summary)
        for t in self._turns:
            parts.append(f"{t.role}: {t.content}")
        return "\n".join(parts)

    def clear(self) -> None:
        """Clear all turns and the summary."""
        self._turns.clear()
        self._summary = None

    @property
    def turn_count(self) -> int:
        return len(self._turns)
