#!/usr/bin/env bash
# Post-install: install Ollama, pull models, create bridge secret, data/workspace folders.
# This runs after the .deb is installed.
set -euo pipefail

JARVIS_LIB_DIR="/usr/local/lib/jarvis"
BRAIN_PYTHON="$JARVIS_LIB_DIR/brain/.venv/bin/python"
FIRST_RUN_SCRIPT="$JARVIS_LIB_DIR/brain/jarvis/system/first_run.py"

echo "==> Jarvis post-install setup"

# Create data and config directories in user's home
DATA_DIR="$HOME/.jarvis/data"
WORKSPACE_DIR="$HOME/.jarvis/workspace"
CONFIG_DIR="$HOME/.jarvis/config"
mkdir -p "$DATA_DIR" "$WORKSPACE_DIR" "$CONFIG_DIR"

# Create bridge secret with owner-only permissions (0600)
SECRET_FILE="$DATA_DIR/bridge_secret"
if [[ ! -f "$SECRET_FILE" ]]; then
    echo "==> Creating bridge secret with owner-only permissions"
    umask 077
    head -c 32 /dev/urandom | base64 > "$SECRET_FILE"
    chmod 600 "$SECRET_FILE"
fi

# Copy config files to user's config dir if they don't exist
if [[ -d "$JARVIS_LIB_DIR/jarvis/config" ]]; then
    for f in "$JARVIS_LIB_DIR/jarvis/config"/*; do
        fname=$(basename "$f")
        if [[ ! -f "$CONFIG_DIR/$fname" ]]; then
            cp "$f" "$CONFIG_DIR/$fname"
        fi
    done
fi

# Install Ollama if missing
echo "==> Checking Ollama installation"
if ! command -v ollama >/dev/null 2>&1; then
    echo "Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
fi

# Ensure Ollama service is running
if command -v systemctl >/dev/null 2>&1; then
    systemctl enable --now ollama 2>/dev/null || true
fi

# Run first_run.py to pull models for this hardware tier
echo "==> Pulling AI models for this hardware tier"
if [[ -f "$FIRST_RUN_SCRIPT" ]] && [[ -x "$BRAIN_PYTHON" ]]; then
    "$BRAIN_PYTHON" "$FIRST_RUN_SCRIPT" || true
else
    echo "WARNING: Could not find brain Python or first_run.py. Models will be pulled on first launch."
fi

# Enable and start the systemd user service
if command -v systemctl >/dev/null 2>&1; then
    echo "==> Enabling Jarvis systemd user service"
    systemctl --user enable jarvis.service 2>/dev/null || true
    # Don't start automatically — user should log in first
fi

echo "==> Jarvis post-install setup complete."
echo "    Log out and log back in to start Jarvis, or run: systemctl --user start jarvis"
