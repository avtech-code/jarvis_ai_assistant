"""Asyncio semaphore limiting parallel model requests by hardware tier."""

from __future__ import annotations

import asyncio
from typing import Callable, TypeVar

T = TypeVar("T")


class ModelPool:
    """Limits concurrent model requests using an asyncio semaphore."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("pool limit must be >= 1")
        self._semaphore = asyncio.Semaphore(limit)
        self._limit = limit

    @property
    def limit(self) -> int:
        return self._limit

    async def acquire(self) -> None:
        await self._semaphore.acquire()

    def release(self) -> None:
        self._semaphore.release()

    async def __aenter__(self):
        await self.acquire()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self.release()

    async def run(self, func: Callable) -> T:
        """Run `func` within the pool's concurrency limit."""
        async with self:
            return await func()
