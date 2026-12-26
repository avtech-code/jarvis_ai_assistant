"""One stdin reader shared by the chat prompt and tool approvals.

Two separate input() calls fight over the same terminal, so an approval "y"
could be swallowed by the chat prompt. All lines go through here instead.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Optional


class Console:
    def __init__(self) -> None:
        self._lines: asyncio.Queue[Optional[str]] = asyncio.Queue()
        self._approval: Optional[asyncio.Future] = None
        self._lock = asyncio.Lock()
        self._started = False

    def _start(self) -> None:
        if self._started:
            return
        self._started = True
        loop = asyncio.get_running_loop()

        def reader() -> None:
            while True:
                try:
                    line: Optional[str] = input()
                except (EOFError, KeyboardInterrupt, OSError):
                    line = None
                loop.call_soon_threadsafe(self._dispatch, line)
                if line is None:
                    return

        threading.Thread(target=reader, daemon=True).start()

    def _dispatch(self, line: Optional[str]) -> None:
        if self._approval is not None and not self._approval.done():
            self._approval.set_result(line)
            if line is not None:
                return
        self._lines.put_nowait(line)

    async def readline(self, prompt: str) -> Optional[str]:
        """Return the next chat line, or None at end of input."""
        self._start()
        print(prompt, end="", flush=True)
        return await self._lines.get()

    async def confirm(self, question: str, timeout: float = 60.0) -> bool:
        """Ask y/n. No answer within the timeout means no."""
        self._start()
        async with self._lock:
            self._approval = asyncio.get_running_loop().create_future()
            print(f"\n{question} (y/n): ", end="", flush=True)
            try:
                answer = await asyncio.wait_for(self._approval, timeout)
            except asyncio.TimeoutError:
                return False
            finally:
                self._approval = None
            return (answer or "").strip().lower() in ("y", "yes")