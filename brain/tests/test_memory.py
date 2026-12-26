"""Tests for the memory layer."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

import pytest

from jarvis.memory.short_term import ShortTermMemory, Turn
from jarvis.memory.embeddings import Embeddings
from jarvis.memory.long_term import LongTermMemory
from jarvis.memory.extractor import MemoryExtractor, redact_secrets, contains_secrets


# ---- Short-term memory tests ----


def test_short_term_add_and_context():
    """Adding turns and getting context works."""
    stm = ShortTermMemory(max_turns=5)
    stm.add("user", "hello")
    stm.add("assistant", "hi there")
    ctx = stm.get_context()
    assert "user: hello" in ctx
    assert "assistant: hi there" in ctx


def test_short_term_summarises_when_over_limit():
    """Older turns are summarised when over the limit."""
    stm = ShortTermMemory(max_turns=3)
    for i in range(6):
        stm.add("user", f"message {i}")
    ctx = stm.get_context()
    # Should contain "Earlier conversation summary" for summarised turns
    assert "Earlier conversation summary" in ctx or len(stm._turns) <= 3


def test_short_term_clear():
    """Clear removes all turns and summary."""
    stm = ShortTermMemory(max_turns=5)
    stm.add("user", "test")
    stm.clear()
    assert stm.turn_count == 0
    assert stm.get_context() == ""


# ---- Embeddings tests ----


def test_embeddings_init():
    """Embeddings client initialises with defaults."""
    emb = Embeddings()
    assert emb.model == "nomic-embed-text"
    assert emb.base_url == "http://127.0.0.1:11434"


# ---- Long-term memory tests ----


@pytest.fixture
def memory_db():
    with tempfile.TemporaryDirectory() as tmp:
        db = LongTermMemory(db_path=str(Path(tmp) / "test.sqlite3"))
        yield db
        db.close()


def test_save_and_retrieve(memory_db):
    """Saving and retrieving a memory record works."""
    mem_id = memory_db.save(
        memory_type="fact",
        content="The user likes dark mode",
        embedding=[0.1, 0.2, 0.3],
    )
    assert mem_id > 0

    all_records = memory_db.get_all()
    assert len(all_records) == 1
    assert all_records[0].memory_type == "fact"
    assert all_records[0].content == "The user likes dark mode"


@pytest.mark.asyncio
async def test_save_and_retrieve_across_sessions_with_fake_embedder():
    """Save with real embeddings in one session, retrieve in a new session."""

    class FakeEmbeddings:
        """Deterministic fake embedder for testing."""

        def __init__(self) -> None:
            self._vectors: dict[str, list[float]] = {}

        async def embed(self, text: str) -> Optional[list[float]]:
            if text not in self._vectors:
                # Simple deterministic vector from text
                h = abs(hash(text)) % 1000
                self._vectors[text] = [float(h) / 1000.0, 0.5, 0.5]
            return self._vectors[text]

    embedder = FakeEmbeddings()

    with tempfile.TemporaryDirectory() as tmp:
        db_path = str(Path(tmp) / "test.sqlite3")

        # Session 1: save with embedding
        db1 = LongTermMemory(db_path=db_path)
        emb = await embedder.embed("The user likes dark mode")
        assert emb is not None
        mem_id = db1.save(
            memory_type="fact",
            content="The user likes dark mode",
            embedding=emb,
        )
        assert mem_id > 0
        db1.close()

        # Session 2: retrieve with query embedding
        db2 = LongTermMemory(db_path=db_path)
        query_emb = await embedder.embed("dark mode preference")
        assert query_emb is not None
        results = db2.search(
            query_embedding=query_emb, top_k=5, threshold=0.1
        )
        assert len(results) >= 1
        assert any("dark mode" in r.content for r in results)
        db2.close()


def test_search_returns_top_matches(memory_db):
    """Search returns matches above the threshold."""
    memory_db.save("fact", "User prefers dark mode", embedding=[1.0, 0.0, 0.0])
    memory_db.save("fact", "User likes Python", embedding=[0.0, 1.0, 0.0])
    memory_db.save("preference", "Vim editor", embedding=[1.0, 0.0, 0.0])

    results = memory_db.search(query_embedding=[1.0, 0.0, 0.0], top_k=5, threshold=0.5)
    assert len(results) >= 1
    # The two [1.0, 0.0, 0.0] embeddings should match with similarity 1.0
    assert any(r.content == "User prefers dark mode" for r in results)
    assert any(r.content == "Vim editor" for r in results)


def test_search_respects_threshold(memory_db):
    """Search only returns results above the threshold."""
    memory_db.save("fact", "high similarity", embedding=[1.0, 0.0, 0.0])
    memory_db.save("fact", "low similarity", embedding=[0.0, 1.0, 0.0])

    results = memory_db.search(
        query_embedding=[1.0, 0.0, 0.0], top_k=5, threshold=0.9
    )
    assert len(results) == 1
    assert results[0].content == "high similarity"


def test_search_filters_by_type(memory_db):
    """Search can filter by memory_type."""
    memory_db.save("fact", "fact content", embedding=[1.0, 0.0, 0.0])
    memory_db.save("preference", "pref content", embedding=[1.0, 0.0, 0.0])

    results = memory_db.search(
        query_embedding=[1.0, 0.0, 0.0], memory_type="fact", top_k=5, threshold=0.1
    )
    assert len(results) == 1
    assert results[0].memory_type == "fact"


def test_delete_memory(memory_db):
    """Delete removes a memory record."""
    mem_id = memory_db.save("fact", "to be deleted", embedding=[0.5, 0.5, 0.5])
    assert memory_db.delete(mem_id) is True
    assert memory_db.delete(mem_id) is False  # already deleted
    assert len(memory_db.get_all()) == 0


def test_memory_survives_restart():
    """Memory persists across LongTermMemory instances (restart)."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = str(Path(tmp) / "persist.sqlite3")
        db1 = LongTermMemory(db_path=db_path)
        db1.save("fact", "persistent fact", embedding=[0.7, 0.7, 0.7])
        db1.close()

        db2 = LongTermMemory(db_path=db_path)
        records = db2.get_all()
        assert len(records) == 1
        assert records[0].content == "persistent fact"
        db2.close()


# ---- Extractor tests ----


def test_redact_secrets_api_key():
    """API keys are redacted."""
    assert "sk-1234567890abcdefghij" not in redact_secrets("key: sk-1234567890abcdefghij")
    assert "[REDACTED]" in redact_secrets("key: sk-1234567890abcdefghij")


def test_redact_secrets_credit_card():
    """Credit card numbers are redacted."""
    result = redact_secrets("card: 4111-1111-1111-1111")
    assert "4111-1111-1111-1111" not in result
    assert "[REDACTED]" in result


def test_redact_secrets_password():
    """Passwords are redacted."""
    result = redact_secrets("password=secret123")
    assert "secret123" not in result
    assert "[REDACTED]" in result


def test_contains_secrets():
    """contains_secrets detects secret patterns."""
    assert contains_secrets("my key is sk-abcdef12345678901234")
    assert contains_secrets("password=hunter2")
    assert not contains_secrets("hello world")


@pytest.mark.asyncio
async def test_extractor_skips_all_secret_content():
    """Content that is entirely a secret is skipped."""
    with tempfile.TemporaryDirectory() as tmp:
        db = LongTermMemory(db_path=str(Path(tmp) / "test.sqlite3"))
        extractor = MemoryExtractor(db)
        result = await extractor.extract_and_save(
            task_description="sk-1234567890abcdefghij",
            task_result="done",
        )
        assert result is None
        assert len(db.get_all()) == 0
        db.close()


@pytest.mark.asyncio
async def test_extractor_saves_outcome(memory_db):
    """A normal task outcome is saved to memory."""
    extractor = MemoryExtractor(memory_db)
    mem_id = await extractor.extract_and_save(
        task_description="Create a website",
        task_result="Website created at workspace/default/index.html",
        memory_type="outcome",
    )
    assert mem_id is not None
    records = memory_db.get_all()
    assert len(records) == 1
    assert "Create a website" in records[0].content
    assert "Website created" in records[0].content


@pytest.mark.asyncio
async def test_extractor_redacts_secrets_in_saved_content(memory_db):
    """Secrets are redacted in saved memory content."""
    extractor = MemoryExtractor(memory_db)
    await extractor.extract_and_save(
        task_description="Deploy with key sk-1234567890abcdefghij",
        task_result="Deployed successfully",
        memory_type="outcome",
    )
    records = memory_db.get_all()
    assert len(records) == 1
    assert "sk-1234567890abcdefghij" not in records[0].content
    assert "[REDACTED]" in records[0].content


@pytest.mark.asyncio
async def test_extractor_save_fact(memory_db):
    """save_fact stores a fact."""
    extractor = MemoryExtractor(memory_db)
    mem_id = await extractor.save_fact("The user prefers dark mode")
    assert mem_id is not None
    records = memory_db.get_all()
    assert records[0].memory_type == "fact"


@pytest.mark.asyncio
async def test_extractor_save_preference(memory_db):
    """save_preference stores a preference."""
    extractor = MemoryExtractor(memory_db)
    mem_id = await extractor.save_preference("Use Vim keybindings")
    assert mem_id is not None
    records = memory_db.get_all()
    assert records[0].memory_type == "preference"
