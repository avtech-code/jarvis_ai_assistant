"""Tie the router, agent loop and verifier together."""

from __future__ import annotations

from ..tasks.background import LimitedLLM

from typing import Optional

from .router import Router, RouteDecision
from .verifier import Verifier, VerificationResult
from ..agents.base import AgentBase, AgentResult
from ..memory.short_term import ShortTermMemory
from ..memory.long_term import LongTermMemory
from ..memory.extractor import MemoryExtractor
from ..memory.embeddings import Embeddings
from ..core.planner import Plan, TaskPart, Planner
from ..tasks.contract import Contract
from ..llm.pool import ModelPool


class Orchestrator:
    """Coordinates routing, agent execution, verification, and memory."""

    def __init__(
        self,
        agent: AgentBase,
        router: Router | None = None,
        verifier: Verifier | None = None,
        short_term: ShortTermMemory | None = None,
        long_term: LongTermMemory | None = None,
        extractor: MemoryExtractor | None = None,
        embeddings: Optional[Embeddings] = None,
        repair_limit: int = 2,
        max_parallel_tasks: int = 2,
        max_parallel_model_requests: int = 1,
        sandbox=None,
    ) -> None:
        self.agent = agent
        self.sandbox = sandbox
        self._model_gate = None
        self.router = router or Router()
        self.verifier = verifier or Verifier()
        self.short_term = short_term or ShortTermMemory()
        self.long_term = long_term
        self.extractor = extractor
        self.embeddings = embeddings
        self.repair_limit = repair_limit
        self.max_parallel_tasks = max_parallel_tasks
        self.max_parallel_model_requests = max_parallel_model_requests
        self.planner = Planner(llm=agent.llm)

    async def handle_request(
        self,
        user_request: str,
        available_tools: list[str],
        contract: Optional[Contract] = None,
    ) -> str:
        """Handle a user request: retrieve memory, route, execute, verify, remember, answer."""
        # 1. Retrieve memories at the start of each request (information, not instructions)
        memory_context = ""
        if self.long_term is not None:
            query_embedding: Optional[list[float]] = None
            if self.embeddings is not None:
                query_embedding = await self.embeddings.embed(user_request)

            if query_embedding is not None:
                memories = self.long_term.search(
                    query_embedding=query_embedding, top_k=3, threshold=0.3
                )
            else:
                memories = []
            if memories:
                mem_lines = [f"- [{m.memory_type}] {m.content}" for m in memories]
                memory_context = "Relevant memories (information only):\n" + "\n".join(
                    mem_lines
                )

        # 2. Build the full request with memory context injected as information
        history = self.short_term.get_context()
        context = [c for c in (memory_context,) if c]
        if history:
            context.append(f"Recent conversation (information only):\n{history}")
        full_request = user_request
        if context:
            full_request = "\n\n".join(context + [f"User request: {user_request}"])

        # 3. Plan the request using the model
        plan = await self.planner.split(user_request)

        # 4. Execute: single part -> direct agent; multi-part -> parallel execution
        if len(plan.parts) == 1:
            decision = self.router.route(user_request, available_tools)
            if decision.direct_tool:
                result = await self.agent.run(
                    full_request, tool_names=[decision.direct_tool]
                )
            else:
                result = await self.agent.run(full_request)
            if not result.ok:
                answer = f"Error: {result.error or 'unknown error'}"
            else:
                verification = self.verifier.verify(result.text, expected_type="text")
                if not verification.ok:
                    answer = (
                        f"Verification warning: {verification.message}\n\n{result.text}"
                    )
                else:
                    answer = result.text or "No result returned."
        else:
            answer = await self.run_multi_part_plan(
                plan, contract=contract, available_tools=available_tools
            )

        # 5. Store the turn in short-term memory
        self.short_term.add("user", user_request)
        self.short_term.add("assistant", answer)

        # 6. Extract and save lasting memories when a task ends
        if self.extractor is not None and self.long_term is not None and not answer.startswith("Error:"):
            await self.extractor.extract_and_save(
                task_description=user_request,
                task_result=answer,
                memory_type="outcome",
            )

        return answer

    async def run_multi_part_plan(
        self,
        plan: Plan,
        contract: Optional[Contract] = None,
        available_tools: Optional[list[str]] = None,
    ) -> str:
        """Run a multi-part plan with parallel execution and repair.

        Each part runs through a Worker. After all parts finish, the verifier
        checks the combined result and may send failed parts back for repair
        (up to repair_limit times).
        """
        from ..tasks.manager import TaskManager, TaskResult

        pool = ModelPool(limit=self.max_parallel_model_requests)
        manager = TaskManager(
            pool=pool,
            max_parallel_tasks=self.max_parallel_tasks, default_timeout=900.0
        )

        async def run_part(part: TaskPart) -> str:
            # Build the part's input: description + dependency files
            dep_files = {}
            for dep_id in part.depends_on:
                dep_part = next((p for p in plan.parts if p.id == dep_id), None)
                if dep_part and dep_part.output_file:
                    try:
                        content = self.sandbox.read(
                            contract.project if contract else "default",
                            dep_part.output_file,
                        )
                        dep_files[dep_part.output_file] = content.decode("utf-8", "replace")
                    except Exception:  # noqa: BLE001
                        dep_files[dep_part.output_file] = ""

            # Construct input for this part
            part_input = part.description
            if dep_files:
                dep_text = "\n".join(
                    f"--- {fname} ---\n{content}"
                    for fname, content in dep_files.items()
                )
                part_input = (
                    f"{part.description}\n\nDependency files:\n{dep_text}"
                )

            # Create a worker for this part
            from ..agents.worker import Worker

            if self._model_gate is None:
                self._model_gate = LimitedLLM(self.agent.llm, self.max_parallel_model_requests or 1)
            w = Worker(
                llm=self._model_gate,
                policy=self.agent.policy,
                sandbox=self.sandbox,
                project=contract.project if contract else "default",
                contract=contract
                or Contract(
                    project="default",
                    output_dir="workspace",
                    files={},
                ),
            )
            output = await w.run_part(part, part_input)
            if output.startswith("Error"):
                raise RuntimeError(output)
            return output

        results = await manager.run_plan(plan, run_part)

        # Combine results
        combined = []
        for part_id in sorted(results.keys()):
            r = results[part_id]
            if r.status == "done":
                combined.append(f"[{part_id}] {r.output}")
            else:
                combined.append(f"[{part_id}] FAILED: {r.error}")

        combined_text = "\n".join(combined)

        # Verify combined result
        verification = self.verifier.verify(combined_text, expected_type="text")
        if verification.ok and all(r.status == "done" for r in results.values()):
            return combined_text

        # Repair: send failed parts back (up to repair_limit times)
        repair_attempts = 0
        while repair_attempts < self.repair_limit:
            failed_parts = [pid for pid, r in results.items() if r.status != "done"]
            if not failed_parts:
                break
            repair_attempts += 1
            for pid in failed_parts:
                part = next((p for p in plan.parts if p.id == pid), None)
                if part is None:
                    continue
                try:
                    retry = await run_part(part)
                except Exception as exc:  # noqa: BLE001
                    results[pid] = TaskResult(part_id=pid, status="failed", error=str(exc))
                    continue
                if retry and not retry.startswith("Error"):
                    results[pid] = TaskResult(part_id=pid, status="done", output=retry)

        # Re-combine
        combined = []
        for part_id in sorted(results.keys()):
            r = results[part_id]
            if r.status == "done":
                combined.append(f"[{part_id}] {r.output}")
            else:
                combined.append(f"[{part_id}] FAILED: {r.error}")

        return "\n".join(combined)

    def get_memory_context(self) -> str:
        """Return the short-term memory context for injection."""
        return self.short_term.get_context()

    def close(self) -> None:
        """Close memory connections."""
        if self.long_term is not None:
            self.long_term.close()