"""Embeddings from nomic-embed-text through Ollama."""

from __future__ import annotations

from typing import Optional
import httpx


class Embeddings:
    """Generates embeddings using Ollama's nomic-embed-text model."""

    def __init__(
        self,
        host: str = "127.0.0.1:11434",
        model: str = "nomic-embed-text",
        timeout: float = 30.0,
    ) -> None:
        self.base_url = f"http://{host}"
        self.model = model
        self.timeout = timeout

    async def embed(self, text: str) -> Optional[list[float]]:
        """Return the embedding vector for text, or None on failure."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": self.model, "prompt": text},
                )
                resp.raise_for_status()
                data = resp.json()
                embedding = data.get("embedding")
                if isinstance(embedding, list):
                    return [float(x) for x in embedding]
        except Exception:  # noqa: BLE001
            pass
        return None
