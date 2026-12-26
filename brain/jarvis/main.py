"""Entry point for the Jarvis brain (Python) - text chat loop."""

from __future__ import annotations

from .tasks.background import Background
from .console import Console

import asyncio
import functools
import sys
from pathlib import Path
from typing import Callable

from .llm.ollama_client import OllamaClient
from .safety.permissions import load_policy, Permission
from .safety.sandbox import Sandbox, SandboxLimits
from .agents.base import AgentBase
from .agents.files import make_file_tools
from .agents.desktop import DesktopAgent, DesktopAction, ActionReply
from .core.orchestrator import Orchestrator
from .config import load_settings
from .memory.embeddings import Embeddings
from .memory.short_term import ShortTermMemory
from .memory.long_term import LongTermMemory
from .memory.extractor import MemoryExtractor
from .voice.tts import TTS
from .mcp.hub import MCPHub
from .system.model_select import select_tier
from .system.profile import get_profile
from .system.metrics import collect_metrics
from .bridge.server import BridgeServer, create_token_file


async def chat_loop() -> None:
    """Run a text chat loop with the user."""
    settings = load_settings()
    policy = load_policy()
    root = Path(__file__).resolve().parents[2]
    workspace = root / settings.workspace.path  # same folder from any start directory
    sandbox = Sandbox(
        workspace,
        SandboxLimits(settings.limits.max_file_size_mb, settings.limits.max_file_count),
    )
    console = Console()
    file_tools, file_tool_schemas = make_file_tools(sandbox)

    # Select hardware tier for parallelism limits
    profile = get_profile()
    tier = select_tier(profile)
    llm = OllamaClient(host=settings.ollama.host, model=tier.llm, timeout=300.0)
    print(f"Hardware tier: {tier.name} (LLM: {tier.llm}, "
          f"max_parallel_tasks: {tier.max_parallel_tasks}, "
          f"max_parallel_model_requests: {tier.max_parallel_model_requests})")

    # ---- Bridge server (brain side) ----
    # Create token file and start the WebSocket server on localhost only.
    data_dir = Path.home() / ".jarvis" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    token_path = data_dir / "bridge_secret"
    token = create_token_file(token_path)

    bridge_server = BridgeServer(
        host="127.0.0.1",
        port=8765,
        token_file=token_path,
    )
    await bridge_server.start()
    print(f"Bridge server listening on 127.0.0.1:8765 (token file: {token_path})")

    # ---- Desktop agent ----
    # Sends action requests to the body over the bridge and handles replies.

    async def send_lease_request(task_id: str) -> bool:
        """Request a desktop lease from the body."""
        reply = await bridge_server.send_request(
            {"type": "lease_request", "task_id": task_id}, timeout=5.0
        )
        if reply is None:
            return False
        return reply.get("status") == "lease_granted"

    async def send_desktop_action(action: DesktopAction) -> ActionReply:
        """Send an ActionRequest to the body and wait for ActionResult."""
        req = {
            "type": "action_request",
            "task_id": action.task_id,
            "action_type": action.action_type,
            "payload": action.payload,
        }
        reply = await bridge_server.send_request(req, timeout=120.0)
        if reply is None:
            return ActionReply(status="failed", reason="no body connected")
        status = reply.get("status", "failed")
        reason = reply.get("reason", "no reason")
        return ActionReply(status=status, reason=reason)

    desktop_agent = DesktopAgent(
        send_fn=send_desktop_action,
        send_lease_request=send_lease_request,
        max_retries=2,
    )

    desktop_tool_schema = {
        "description": "Perform a desktop action (click, type, key, observe the screen). "
                       "The desktop body asks the user before risky actions.",
        "parameters": {
            "type": "object",
            "properties": {
                "action_type": {
                    "type": "string",
                    "description": "Type of desktop action: click, type_text, key, observe",
                },
                "payload": {
                    "type": "object",
                    "description": "Action-specific parameters (e.g., x/y coordinates for click, text to type)",
                },
            },
            "required": ["action_type", "payload"],
            "additionalProperties": False,
        },
    }

    # ---- Collect all tools ----
    all_tools: dict[str, Callable] = dict(file_tools)
    all_tool_schemas: dict[str, dict] = dict(file_tool_schemas)
    all_tools["desktop_action"] = desktop_agent.send_action
    all_tool_schemas["desktop_action"] = desktop_tool_schema

    # Load tools through MCP hub; external tools default to ask
    hub = MCPHub()
    servers = Path(__file__).resolve().parents[2] / "mcp_servers"
    hub.add_server("files", [sys.executable, str(servers / "files_server.py"), str(workspace / "default")])
    hub.add_server("system", [sys.executable, str(servers / "system_server.py")])
    try:
        mcp_tools = await hub.connect_all()
        for mcp_tool in mcp_tools:
            func = mcp_tool["function"]
            name = func["name"]
            # Unlisted external tools ask; rules in server_permissions.toml win
            policy._rules.setdefault(name, Permission.ASK)
            all_tools[name] = functools.partial(
                lambda tool, **kwargs: hub.call(tool, kwargs), name
            )
            all_tool_schemas[name] = func
    except Exception as exc:  # noqa: BLE001
        print(f"MCP hub unavailable: {exc}")

    agent = AgentBase(
        llm=llm,
        policy=policy,
        tools=all_tools,
        tool_schemas=all_tool_schemas,
        step_limit=10,
        time_limit_seconds=600.0,
        confirm=console.confirm,
        needs_confirm=lambda name, args: name == "file_write"
        and sandbox.exists("default", str(args.get("path", ""))),
    )

    # Wire up memory
    short_term = ShortTermMemory(max_turns=20)
    long_term = LongTermMemory(db_path="data/memory.sqlite3")
    embeddings = Embeddings(host=settings.ollama.host)
    extractor = MemoryExtractor(long_term, embeddings=embeddings)

    # Voice output
    tts = TTS(voice_path=None, sample_rate=22050)

    orchestrator = Orchestrator(
        agent=agent,
        short_term=short_term,
        long_term=long_term,
        extractor=extractor,
        embeddings=embeddings,
        max_parallel_tasks=tier.max_parallel_tasks,
        max_parallel_model_requests=tier.max_parallel_model_requests,
        sandbox=sandbox,
    )

    available_tools = list(all_tools.keys())
    print("Jarvis brain. Type 'quit' to exit, 'voice' for voice mode.\n")

    background = Background(
        lambda text: orchestrator.handle_request(user_request=text, available_tools=available_tools),
        limit=tier.max_parallel_model_requests,
    )
    print("Background tasks: /bg <request>, /tasks, /cancel <number>\n")

    # Wire incoming bridge events (frontend chat & background task controls)
    active_bg_tasks: dict[str, asyncio.Task] = {}
    reply_tasks: set[asyncio.Task] = set()

    async def handle_bridge_event(data: dict) -> None:
        if data.get("type") == "stop":
            for t in [*reply_tasks, *active_bg_tasks.values()]:
                t.cancel()
            await bridge_server.broadcast(
                {"type": "stop", "reason": str(data.get("reason", "user stop"))}
            )
            return
        if data.get("type") != "event":
            return
        kind = data.get("kind")
        payload = data.get("data") or {}

        if kind == "user_command":
            text = str(payload.get("text", "")).strip()
            if not text:
                return

            async def _reply() -> None:
                try:
                    answer = await orchestrator.handle_request(
                        user_request=text,
                        available_tools=available_tools,
                    )
                except Exception as exc:  # noqa: BLE001
                    answer = f"Error: {exc}"
                await bridge_server.broadcast(
                    {"type": "event", "kind": "chat_reply", "data": {"text": answer}}
                )

            # A new command from the user clears an earlier emergency stop
            await bridge_server.broadcast({"type": "event", "kind": "resume", "data": {}})
            reply = asyncio.create_task(_reply())
            reply_tasks.add(reply)
            reply.add_done_callback(reply_tasks.discard)

        elif kind == "bg_start":
            task_id = str(payload.get("id", ""))
            text = str(payload.get("text", "")).strip()
            if not task_id or not text:
                return
            await bridge_server.broadcast(
                {
                    "type": "event",
                    "kind": "task_started",
                    "data": {"id": task_id, "name": text, "progress": 10},
                }
            )

            await bridge_server.broadcast({"type": "event", "kind": "resume", "data": {}})

            async def _run_bg() -> None:
                ok = True
                try:
                    answer = await orchestrator.handle_request(
                        user_request=text,
                        available_tools=available_tools,
                    )
                    await bridge_server.broadcast(
                        {"type": "event", "kind": "chat_reply", "data": {"text": f"[Task #{task_id}] {answer}"}}
                    )
                except asyncio.CancelledError:
                    ok = False
                except Exception as exc:  # noqa: BLE001
                    ok = False
                    await bridge_server.broadcast(
                        {"type": "event", "kind": "chat_reply", "data": {"text": f"[Task #{task_id}] Error: {exc}"}}
                    )
                finally:
                    active_bg_tasks.pop(task_id, None)
                    await bridge_server.broadcast(
                        {"type": "event", "kind": "task_done", "data": {"id": task_id, "ok": ok}}
                    )

            active_bg_tasks[task_id] = asyncio.create_task(_run_bg())

        elif kind == "bg_cancel":
            task_id = str(payload.get("id", ""))
            task = active_bg_tasks.pop(task_id, None)
            if task and not task.done():
                task.cancel()

    bridge_server.on_message = handle_bridge_event

    async def metrics_loop() -> None:
        while True:
            try:
                metrics = await asyncio.to_thread(collect_metrics)
                await bridge_server.broadcast(
                    {"type": "event", "kind": "system_metrics", "data": metrics}
                )
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(2.0)

    metrics_task = asyncio.create_task(metrics_loop())

    try:
        voice_mode = False
        while True:
            line = await console.readline("[voice] " if voice_mode else "You: ")
            if line is None:
                print("\nGoodbye.")
                break
            user_input = line.strip()

            if user_input.lower() in ("quit", "exit", "q"):
                print("Goodbye.")
                break
            if not user_input:
                continue

            if user_input.lower() == "voice":
                voice_mode = not voice_mode
                print(f"[voice mode: {'on' if voice_mode else 'off'}]")
                continue

            if user_input.startswith("/bg "):
                print(f"started task {background.start(user_input[4:])}")
                continue
            if user_input == "/tasks":
                print(background.status())
                continue
            if user_input.startswith("/cancel "):
                number = user_input[8:].strip()
                done = number.isdigit() and background.cancel(int(number))
                print("cancelled" if done else "no running task with that number")
                continue

            answer = await orchestrator.handle_request(
                user_request=user_input,
                available_tools=available_tools,
            )
            print(f"\nJarvis: {answer}\n")
            if voice_mode:
                # No microphone stream yet: speak the reply to the typed text
                speech = tts.synthesize(answer)
                print(f"[TTS audio {len(speech.audio_bytes)} bytes]")
    finally:
        metrics_task.cancel()
        for t in list(active_bg_tasks.values()):
            t.cancel()
        await bridge_server.stop()
        orchestrator.close()


def main() -> None:
    """Print the brain identifier."""
    print("jarvis brain")


if __name__ == "__main__":
    main()
    asyncio.run(chat_loop())