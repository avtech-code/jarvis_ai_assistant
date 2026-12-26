#!/usr/bin/env bash
# Start brain and body together for development.
#
# Usage: ./scripts/run_dev.sh
#
# This starts:
#   - The Python brain (jarvis.main) in the foreground for text chat
#   - The Rust body (jarvis-body) in the background via cargo
#
# Both programs communicate over a localhost WebSocket with a secret token.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# Create bridge secret if it doesn't exist
DATA_DIR="$ROOT_DIR/data"
SECRET_FILE="$DATA_DIR/bridge_secret"
mkdir -p "$DATA_DIR"
if [[ ! -f "$SECRET_FILE" ]]; then
    umask 077
    head -c 32 /dev/urandom | base64 > "$SECRET_FILE"
    chmod 600 "$SECRET_FILE"
fi
export JARVIS_BRIDGE_TOKEN=$(cat "$SECRET_FILE")

echo "==> Starting Jarvis (development mode)"
echo "    Bridge token: [hidden]"
echo ""

cd "$ROOT_DIR/body"
cargo run &
BODY_PID=$!

echo "==> Body PID: $BODY_PID"
echo ""

# Cleanup on exit
cleanup() {
    echo ""
    echo "==> Stopping Jarvis..."
    kill $BODY_PID 2>/dev/null || true
    wait $BODY_PID 2>/dev/null || true
    echo "==> Stopped."
}
trap cleanup INT TERM

# Run brain in the foreground so the user can chat interactively
cd "$ROOT_DIR/brain"
uv run python -m jarvis.main

# If brain exits, kill body too
kill $BODY_PID 2>/dev/null || true
