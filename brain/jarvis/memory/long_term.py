"""SQLite with sqlite-vec for facts, preferences, and task outcomes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import math
import sqlite3


@dataclass
class MemoryRecord:
    """A stored memory record."""

    id: Optional[int]
    memory_type: str  # "fact", "preference", "outcome"
    content: str
    timestamp: str
    embedding: Optional[list[float]] = None


class LongTermMemory:
    """Persistent memory in SQLite with vector similarity search.

    Stores facts, preferences, and task outcomes with a type, timestamp,
    and embedding. Search returns the top matches above a similarity
    threshold. Supports delete so the user can make Jarvis forget something.
    """

    def __init__(
        self,
        db_path: str | Path = "data/memory.sqlite3",
        embedding_dim: int = 768,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.embedding_dim = embedding_dim
        self._conn = self._open_db()
        self._create_tables()

    def _open_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        # Try to load the sqlite-vec extension for vector search
        try:
            conn.enable_load_extension(True)
            conn.load_extension("vec0")
        except Exception:  # noqa: BLE001
            # Fall back to Python-side cosine similarity
            pass
        return conn

    def _create_tables(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_type TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                embedding BLOB
            )
            """
        )
        self._conn.commit()

    def _serialize_embedding(self, embedding: list[float]) -> bytes:
        """Serialize a float32 embedding to bytes."""
        import struct

        return struct.pack(f"{len(embedding)}f", *embedding)

    def _deserialize_embedding(self, data: bytes) -> list[float]:
        """Deserialize bytes back to a float32 embedding."""
        import struct

        n = len(data) // 4
        return list(struct.unpack(f"{n}f", data))

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def save(
        self,
        memory_type: str,
        content: str,
        embedding: Optional[list[float]] = None,
    ) -> int:
        """Save a memory record and return its id."""
        timestamp = datetime.now(timezone.utc).isoformat()
        embedding_bytes = (
            self._serialize_embedding(embedding) if embedding else None
        )
        cursor = self._conn.execute(
            """
            INSERT INTO memories (memory_type, content, timestamp, embedding)
            VALUES (?, ?, ?, ?)
            """,
            (memory_type, content, timestamp, embedding_bytes),
        )
        self._conn.commit()
        return cursor.lastrowid or 0

    def search(
        self,
        query_embedding: list[float],
        memory_type: Optional[str] = None,
        top_k: int = 5,
        threshold: float = 0.5,
    ) -> list[MemoryRecord]:
        """Return the top-k memories above the similarity threshold."""
        rows = self._conn.execute(
            "SELECT id, memory_type, content, timestamp, embedding FROM memories"
        ).fetchall()

        results: list[MemoryRecord] = []
        for row in rows:
            if memory_type and row["memory_type"] != memory_type:
                continue
            emb_data = row["embedding"]
            if emb_data is None:
                continue
            stored_emb = self._deserialize_embedding(emb_data)
            sim = self._cosine_similarity(query_embedding, stored_emb)
            if sim >= threshold:
                results.append(
                    MemoryRecord(
                        id=row["id"],
                        memory_type=row["memory_type"],
                        content=row["content"],
                        timestamp=row["timestamp"],
                        embedding=stored_emb,
                    )
                )

        # Sort by similarity (we need to recompute for sorting)
        results.sort(
            key=lambda r: self._cosine_similarity(query_embedding, r.embedding or []),
            reverse=True,
        )
        return results[:top_k]

    def delete(self, memory_id: int) -> bool:
        """Delete a memory record by id. Returns True if deleted."""
        cursor = self._conn.execute(
            "DELETE FROM memories WHERE id = ?", (memory_id,)
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def get_all(self) -> list[MemoryRecord]:
        """Return all memory records (for testing / persistence checks)."""
        rows = self._conn.execute(
            "SELECT id, memory_type, content, timestamp, embedding FROM memories"
        ).fetchall()
        return [
            MemoryRecord(
                id=row["id"],
                memory_type=row["memory_type"],
                content=row["content"],
                timestamp=row["timestamp"],
                embedding=self._deserialize_embedding(row["embedding"])
                if row["embedding"]
                else None,
            )
            for row in rows
        ]

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()
