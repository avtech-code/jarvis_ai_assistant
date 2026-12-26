"""Run requests in the background so the chat stays free."""
import asyncio
from contextvars import ContextVar

# True inside a background task: there is nobody to answer an approval prompt.
in_background: ContextVar[bool] = ContextVar("in_background", default=False)


class Background:
    def __init__(self, handler, limit: int = 1, notify=print) -> None:
        self.handler, self.notify = handler, notify
        self.gate = asyncio.Semaphore(limit)
        self.jobs: dict[int, tuple[str, asyncio.Task]] = {}

    def start(self, request: str) -> int:
        number = len(self.jobs) + 1
        self.jobs[number] = (request, asyncio.create_task(self._run(number, request)))
        return number

    async def _run(self, number: int, request: str) -> None:
        in_background.set(True)
        try:
            async with self.gate:
                answer = await self.handler(request)
            self.notify(f"\n[task {number} finished]\n{answer}")
        except Exception as exc:  # one task must not stop the others
            self.notify(f"\n[task {number} failed] {exc}")

    def status(self) -> str:
        lines = [
            f"{n}. {'cancelled' if t.cancelled() else 'finished' if t.done() else 'waiting or running'}: {r}"
            for n, (r, t) in self.jobs.items()
        ]
        return "\n".join(lines) or "no tasks"

    def cancel(self, number: int) -> bool:
        return number in self.jobs and self.jobs[number][1].cancel()


class LimitedLLM:
    """Cap how many model requests run at the same moment."""

    def __init__(self, llm, limit: int) -> None:
        self.llm, self.gate = llm, asyncio.Semaphore(limit)

    async def chat(self, *args, **kwargs):
        async with self.gate:
            return await self.llm.chat(*args, **kwargs)