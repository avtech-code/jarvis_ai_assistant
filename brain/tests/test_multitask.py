import asyncio
from jarvis.tasks.background import Background, in_background


async def test_background_tasks_respect_limit_and_survive_failure():
    running, peak, out = 0, 0, []

    async def handler(text):
        nonlocal running, peak
        assert in_background.get()
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1
        if text == "bad":
            raise RuntimeError("boom")
        return text

    jobs = Background(handler, limit=2, notify=out.append)
    for text in ["a", "bad", "c"]:
        jobs.start(text)
    await asyncio.gather(*(task for _, task in jobs.jobs.values()))
    assert peak == 2 and len(out) == 3 and not in_background.get()
    assert any("boom" in line for line in out)


async def test_parallel_parts_really_write_files(tmp_path):
    from types import SimpleNamespace
    from jarvis.core.orchestrator import Orchestrator
    from jarvis.core.planner import Plan, TaskPart
    from jarvis.safety.sandbox import Sandbox

    class LLM:
        async def chat(self, messages, tools=None):
            return SimpleNamespace(text="hello", tool_calls=[])

    agent = SimpleNamespace(llm=LLM(), policy=None)
    orchestrator = Orchestrator(agent=agent, sandbox=Sandbox(tmp_path), max_parallel_model_requests=2)
    plan = Plan(parts=[TaskPart(id=f"p{i}", description="x", depends_on=[], output_file=f"{i}.txt") for i in range(3)])
    print(await orchestrator.run_multi_part_plan(plan))
    assert sorted(Sandbox(tmp_path).list("default")) == ["0.txt", "1.txt", "2.txt"]