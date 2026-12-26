#!/usr/bin/env bash
# Run in its own terminal: approval questions appear here.
set -euo pipefail
SECRET="$HOME/.jarvis/data/bridge_secret"
[[ -f "$SECRET" ]] || { echo "Start scripts/run_dev.sh first."; exit 1; }
cd "$(dirname "$0")/../body"
JARVIS_BRIDGE_TOKEN="$(cat "$SECRET")" exec cargo run