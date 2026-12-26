"""Save lasting facts, preferences, and outcomes when a task ends.

Skips and redacts secrets such as API keys, passwords and card numbers.
"""

from __future__ import annotations

import re
from typing import Optional

from .embeddings import Embeddings
from .long_term import LongTermMemory


# Patterns for secrets that should never be stored in memory
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),          # API keys (sk-...)
    re.compile(r"AKIA[0-9A-Z]{16}"),              # AWS access keys
    re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"),  # credit cards
    re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*\S+"),  # passwords
    re.compile(r"(?i)(api[_-]?key|apikey)\s*[:=]\s*\S+"),   # API key assignments
]


def redact_secrets(text: str) -> str:
    """Redact secret patterns in text, replacing them with [REDACTED]."""
    result = text
    for pattern in SECRET_PATTERNS:
        result = pattern.sub("[REDACTED]", result)
    return result


def contains_secrets(text: str) -> bool:
    """Return True if the text contains any secret patterns."""
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


class MemoryExtractor:
    """Extracts lasting facts, preferences, and outcomes from completed tasks."""

    def __init__(
        self,
        long_term: LongTermMemory,
        embeddings: Optional[Embeddings] = None,
    ) -> None:
        self.long_term = long_term
        self.embeddings = embeddings

    async def _embed(self, text: str) -> Optional[list[float]]:
        """Generate an embedding for text, or None if no embedder configured."""
        if self.embeddings is None:
            return None
        return await self.embeddings.embed(text)

    async def extract_and_save(
        self,
        task_description: str,
        task_result: str,
        memory_type: str = "outcome",
    ) -> Optional[int]:
        """Extract lasting info from a task and save to long-term memory.

        Secrets are redacted before storage. If the content is entirely
        a secret, it is skipped. Real embeddings are generated for the
        stored content.
        """
        # Redact secrets from both task description and result
        safe_description = redact_secrets(task_description)
        safe_result = redact_secrets(task_result)

        # Skip if either is entirely a secret (no meaningful content left)
        if not safe_description.strip() or safe_description == "[REDACTED]":
            return None

        content = f"Task: {safe_description}\nResult: {safe_result}"
        if contains_secrets(content):
            # Content still has secrets we couldn't fully redact; skip
            return None

        embedding = await self._embed(content)
        return self.long_term.save(
            memory_type=memory_type,
            content=content,
            embedding=embedding,
        )

    async def save_fact(self, fact: str) -> Optional[int]:
        """Save a lasting fact (e.g., user preference)."""
        safe_fact = redact_secrets(fact)
        if not safe_fact.strip() or contains_secrets(safe_fact):
            return None
        embedding = await self._embed(safe_fact)
        return self.long_term.save(
            memory_type="fact",
            content=safe_fact,
            embedding=embedding,
        )

    async def save_preference(self, preference: str) -> Optional[int]:
        """Save a user preference."""
        safe_pref = redact_secrets(preference)
        if not safe_pref.strip() or contains_secrets(safe_pref):
            return None
        embedding = await self._embed(safe_pref)
        return self.long_term.save(
            memory_type="preference",
            content=safe_pref,
            embedding=embedding,
        )
