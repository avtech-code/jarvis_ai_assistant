#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="$HOME/.jarvis/data"
TOKEN_FILE="$DATA_DIR/bridge_secret"

mkdir -p "$DATA_DIR"
if [ ! -f "$TOKEN_FILE" ]; then
  python3 -c "import secrets; print(secrets.token_urlsafe(32))" > "$TOKEN_FILE"
  chmod 600 "$TOKEN_FILE"
fi

TOKEN="$(cat "$TOKEN_FILE")"

# Keep stdin open so brain loop runs continuously until shutdown
cleanup() {
  echo "Stopping Jarvis..."
  kill "${BODY_PID:-}" "${BRAIN_PID:-}" 2>/dev/null || true
  wait "${BODY_PID:-}" "${BRAIN_PID:-}" 2>/dev/null || true
}
trap cleanup SIGTERM SIGINT EXIT

echo "[jarvis] Starting brain..."
(
  cd "$ROOT_DIR/brain"
  tail -f /dev/null | uv run python -m jarvis.main
) &
BRAIN_PID=$!

# Give the brain WebSocket server a moment to bind 127.0.0.1:8765
sleep 2

echo "[jarvis] Starting body..."
if [ -x "$ROOT_DIR/body/target/release/jarvis-body" ]; then
  JARVIS_BRIDGE_TOKEN="$TOKEN" "$ROOT_DIR/body/target/release/jarvis-body" <&0 &
else
  JARVIS_BRIDGE_TOKEN="$TOKEN" cargo run --manifest-path "$ROOT_DIR/body/Cargo.toml" <&0 &
fi
BODY_PID=$!

wait -n "$BRAIN_PID" "$BODY_PID"