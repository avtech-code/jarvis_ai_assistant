# Jarvis

A local AI voice assistant that can control your computer. Everything runs on your own machine — no cloud, no remote server.

## Architecture

Two programs on one machine, connected by a localhost-only WebSocket with a secret token:

- **Body (Rust):** microphone, speaker, screen, mouse, keyboard, and the final safety gate.
- **Brain (Python 3.11):** thinking, tool calling, subagents, MCP client, memory, parallel tasks.
- **Frontend (TypeScript/Rust):** Desktop UI with orb and panel, built with Tauri 2, React, TypeScript, and Three.js.

```
jarvis/
├── brain/            # Python brain (3.11, uv-managed)
├── body/             # Rust body (edition 2021)
├── frontend/         # Tauri frontend (React + TypeScript + Three.js)
├── mcp_servers/      # MCP servers (system, files)
├── protocol/         # message formats (bridge messages)
├── config/           # settings and policy files
├── installer/        # platform installers (.deb, etc.)
├── scripts/          # setup and dev scripts
├── workspace/        # generated project files (gitignored)
├── data/             # runtime data (not in git)
├── models/           # downloaded models (not in git)
├── .env.example
├── .gitignore
└── README.md
```

## Core Features

- **Text chat:** Text-based interaction with the brain
- **Voice:** Wake word detection ("Hey Jarvis"), speech-to-text (faster-whisper), text-to-speech (Piper)
- **Desktop control:** Mouse, keyboard, screen observation (Linux X11)
- **Safety:** Dual safety layer (brain permissions + body gate), desktop lease, emergency stop
- **Memory:** Short-term (RAM) and long-term (SQLite + sqlite-vec) with secret redaction
- **MCP:** Model Context Protocol client and hub for external tools
- **Frontend:** Tauri desktop app with 3D orb and control panel

## Core Safety Rules

1. **The brain asks, the body decides.** Every desktop action goes brain → WebSocket → body gate → desktop. The body has the final say.
2. **One policy.** `body/permissions.toml` is the only real policy for desktop actions. `brain/jarvis/safety/permissions.py` is only an early filter. When they disagree, the stricter answer wins. Unknown actions default to `ask`.
3. **Approvals happen on the body.** User yes/no goes straight to the body, never through the brain.
4. **Desktop lease.** Only one task may use mouse/keyboard at a time. The body issues the lease (task ID + expiry).
5. **Sandbox.** All generated project files go inside `workspace/<project>/`. Path traversal is rejected.

## Getting Started

### Prerequisites

- Python 3.11+
- Rust (edition 2021)
- Node.js (for frontend)
- Ollama (for LLM and embeddings)
- Ubuntu Linux (X11 session for desktop control)

### Setup

```bash
# Clone the repo
cd jarvis

# Install system dependencies (Ubuntu)
bash scripts/setup_local.sh

# Install Python dependencies
cd brain
uv sync

# Build the frontend (optional)
cd ../frontend
npm install
cd ..

# Run in development mode
./scripts/run_dev.sh
```

Or start components separately:

```bash
# Brain
cd brain
uv run python -m jarvis.main

# Body
cd body
cargo run

# Frontend (development)
cd frontend
npm run dev
```

## Configuration

- `config/settings.toml` — General settings (Ollama address, bridge port, workspace path)
- `config/server_permissions.toml` — Brain-side tool permissions (safe/ask/blocked)
- `body/permissions.toml` — Body-side desktop action permissions
- `installer/models_manifest.toml` — Hardware tier to model mapping

## Voice Commands

Say "Hey Jarvis" to wake the assistant, then speak your command.

Examples:
- "Hey Jarvis, what time is it?"
- "Hey Jarvis, what files are in my workspace?"
- "Hey Jarvis, open the calculator"

---

## Folder layout

```
jarvis/
├── brain/            # Python brain
├── body/             # Rust body
├── frontend/         # Tauri frontend (React + TypeScript + Three.js)
├── mcp_servers/      # MCP servers (system, files)
├── protocol/         # message formats
├── config/           # settings and policy files
├── installer/        # platform installers
├── scripts/          # setup and dev scripts
├── workspace/        # generated project files
├── data/             # runtime data (not in git)
├── models/           # downloaded models (not in git)
├── .env.example
├── .gitignore
└── README.md
```

## Decisions

- Python 3.11 for the brain, managed by `uv`.
- Rust edition 2021 for the body.
- Tauri 2 with React + TypeScript + Three.js for the frontend.
- Ollama for LLM and embeddings; faster-whisper for STT; Piper for TTS; openWakeWord for wake word.
- `body/permissions.toml` is the single policy source for desktop actions.
- All generated project files live under `workspace/<project>/`.# jarvis_ai_assistant
