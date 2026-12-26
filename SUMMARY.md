# Jarvis — Implementation Summary

Jarvis is a local AI voice assistant that controls your computer. Everything runs on your own machine — no cloud, no remote server.

## Current State

All 11 phases of the spec have been implemented. Both Python brain and Rust body compile and all tests pass.

## Test Results

| Suite | Passed | Failed | Total |
|-------|--------|--------|-------|
| Python (brain) | 142 | 0 | 142 |
| Rust (body) | 53 | 0 | 53 |
| **Total** | **195** | **0** | **195** |

## What Works

### Brain (Python 3.11, uv-managed)
- **LLM layer**: Ollama client with tool calling, retry on malformed calls, timeout handling
- **System profile**: Detects OS, CPU, RAM, GPU name/VRAM via nvidia-smi
- **Model selection**: 5 hardware tiers (cpu_only, low, mid, high, ultra) from `installer/models_manifest.toml`
- **Safety**: Permission policy (safe/ask/blocked/needs_approval), stricter-wins rule, unknown defaults to ask
- **Sandbox**: Path traversal protection, symlink escape rejection, file size/count caps, null byte rejection
- **Safety runner**: Code execution with no network, no secrets, timeout, secret redaction
- **Agents**: Base loop with step/time limits, permission checks, console approval
- **Files agent**: read/write/list/delete through sandbox
- **Desktop agent**: Sends action requests to body, handles all reply types (ok/denied/needs_approval/failed/stopped)
- **Planner**: Model-based request splitting with Pydantic validation, single-part fallback
- **Parallel tasks**: asyncio manager with task IDs, timeouts, cancel, error isolation
- **Memory**: Short-term (RAM), Long-term (SQLite + sqlite-vec with cosine similarity), extractor with secret redaction
- **Orchestrator**: Ties router, agent, verifier, memory together; write-once shared plan
- **MCP**: Client and hub for external servers; external tools default to ask
- **Bridge**: WebSocket server on localhost only, secret token auth, action request/response
- **Voice**: STT (faster-whisper), TTS (Piper), wake word (openWakeWord), VoicePipeline connecting all
- **Router**: Direct tool call vs planning escalation
- **Verifier**: File exists, JSON parses, Python parses, output files exist

### Body (Rust 2021)
- **Bridge client**: WebSocket client with secret token, reconnect with backoff, single connection for send/receive
- **Bridge messages**: All 13 message types (hello, ping, pong, action_request, action_result, approval_needed, lease_granted, lease_revoked, stop, event, audio_chunk, audio_playback, audio_playback_done, barge_in)
- **Safety gate**: Loads `body/permissions.toml`, returns ok/needs_approval/denied with reason
- **Safety lease**: One desktop lease at a time, task ID + expiry, revoke on disconnect/stop/user input
- **Safety stop**: Emergency hotkey, revokes lease and stops everything
- **Safety approval**: On-screen approval, answer never goes through brain
- **Safety redaction**: Removes secrets from logs
- **Desktop**: Linux trait with observe/click/type/key, gate + lease enforcement, observe after every action
- **Audit**: Append-only audit log with secret redaction

### Installer & Packaging
- **build_deb.sh**: Builds .deb package with Rust body + Python brain bundled via uv
- **postinstall.sh**: Installs Ollama, runs first_run.py for model selection, creates bridge secret, data/workspace folders
- **uninstall.sh**: Removes program, asks before deleting user data
- **jarvis-doctor**: Health check for display, mic, speaker, GPU, Ollama/models, bridge secret, workspace, brain/body
- **run_dev.sh**: Starts brain (foreground) + body (background) for development

## What Is NOT Implemented

| Area | Status |
|------|--------|
| Windows support | Stub only (`windows.rs` returns "not supported yet") |
| Tauri frontend | Not built |
| Cloud model provider | Not implemented |
| Real desktop I/O | enigo added to deps but requires libasound2-dev/X11 to actually send input; stubbed in this build |
| Real audio capture/playback | cpal/rodio added as optional features but require libasound2-dev; stubbed in this build |
| Real MCP servers | MCP SDK added but servers are stubs returning placeholder data |
| End-to-end voice test | Requires microphone + speaker + Ollama + models; not tested in CI |
| .deb on clean Ubuntu | Build script exists but not tested on a clean machine |

## How to Run

```bash
# Python tests
cd brain && uv run pytest

# Rust tests
cd body && cargo test && cargo check

# Development (brain in foreground, body in background)
./scripts/run_dev.sh

# Health check
./scripts/jarvis_doctor.py

# Manual LLM test
cd brain && JARVIS_MODEL=llama3.2:1b uv run python scripts/try_llm.py
```

## Limitations

1. **Linux only**: Windows is a stub. Ubuntu X11 is the only tested platform.
2. **No GPU fallback**: Machines without nvidia-smi run `cpu_only` tier (smallest models).
3. **No real audio**: Body audio capture/playback requires libasound2-dev and working ALSA; stubbed in this build.
4. **No real desktop input**: enigo is added but requires X11 display; stubbed in this build.
5. **No .deb testing**: Packaging scripts exist but have not been tested on a clean Ubuntu machine.
6. **No cloud provider**: Only Ollama is supported as LLM backend.
7. **No Tauri frontend**: Text chat only.