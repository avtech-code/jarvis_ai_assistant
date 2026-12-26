"""Manual script: send one prompt to the real local Ollama model."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Make the brain package importable when run from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "brain"))

from jarvis.llm.ollama_client import OllamaClient
from jarvis.llm.base import Message


async def main() -> None:
    import os

    model = os.environ.get("JARVIS_MODEL", "llama3.2:1b")
    client = OllamaClient(model=model)
    result = await client.chat(
        [Message(role="user", content="Say hello in one sentence.")]
    )
    if isinstance(result, Exception):
        print(f"Error: {result}")
        sys.exit(1)
    print(f"Reply: {result.text}")


if __name__ == "__main__":
    asyncio.run(main())
