#!/usr/bin/env bash
# Install Ubuntu system dependencies and toolchains for Jarvis development.
# Safe to run twice (idempotent).
set -euo pipefail

echo "==> Installing system packages (idempotent)"
sudo apt-get update -y
sudo apt-get install -y \
    build-essential \
    pkg-config \
    libasound2-dev \
    libxdo-dev \
    at-spi2-core \
    imagemagick \
    ffmpeg \
    git \
    curl

echo "==> Installing Rust via rustup (idempotent)"
if ! command -v cargo >/dev/null 2>&1; then
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
fi
# shellcheck source=/dev/null
. "$HOME/.cargo/env"

echo "==> Installing uv (idempotent)"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
# shellcheck source=/dev/null
. "$HOME/.local/bin/env"

echo "==> Done. Reopen your shell or run: source \$HOME/.cargo/env && source \$HOME/.local/bin/env"
