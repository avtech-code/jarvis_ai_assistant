#!/usr/bin/env bash
# Build a .deb package for Jarvis on Linux.
#
# This script:
#   1. Builds the Rust body in release mode
#   2. Syncs the Python brain with uv (bundles its own interpreter via uv)
#   3. Creates a .deb package structure under build/
#   4. Builds the .deb with dpkg-deb (if available)
#
# The customer installs no Python — the brain ships with its own uv-managed
# interpreter and dependencies.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="$ROOT_DIR/build"
DEB_DIR="$BUILD_DIR/jarvis-deb"
DEBIAN_DIR="$DEB_DIR/DEBIAN"
BIN_DIR="$DEB_DIR/usr/local/bin"
LIB_DIR="$DEB_DIR/usr/local/lib/jarvis"
SYSTEMD_DIR="$DEB_DIR/lib/systemd/user"
APT_DIR="$DEB_DIR/etc/apt/sources.list.d"

VERSION="0.1.0"
ARCH="amd64"

echo "==> Cleaning previous build artifacts"
rm -rf "$BUILD_DIR"
mkdir -p "$DEBIAN_DIR" "$BIN_DIR" "$LIB_DIR" "$SYSTEMD_DIR" "$APT_DIR"

echo "==> Building Rust body in release mode"
cd "$ROOT_DIR/body"
cargo build --release

echo "==> Syncing Python brain with uv"
cd "$ROOT_DIR/brain"
uv sync --frozen --no-cache 2>/dev/null || uv sync

echo "==> Copying program files"
mkdir -p "$LIB_DIR"
cp "$ROOT_DIR/body/target/release/jarvis-body" "$BIN_DIR/jarvis-body.real"
cp "$ROOT_DIR/body/permissions.toml" "$LIB_DIR/"
for d in brain config mcp_servers protocol scripts; do cp -r "$ROOT_DIR/$d" "$LIB_DIR/"; done
rm -rf "$LIB_DIR/brain/.venv"

cat > "$BIN_DIR/jarvis" <<'EOF'
#!/usr/bin/env bash
# Terminal 1: the brain.
mkdir -p "$HOME/.jarvis/data" && cd "$HOME/.jarvis"
exec /usr/local/lib/jarvis/brain/.venv/bin/python -m jarvis.main "$@"
EOF
cat > "$BIN_DIR/jarvis-body" <<'EOF'
#!/usr/bin/env bash
# Terminal 2: the body. Approval questions appear here.
SECRET="$HOME/.jarvis/data/bridge_secret"
[[ -f "$SECRET" ]] || { echo "Start 'jarvis' in another terminal first."; exit 1; }
cd "$HOME/.jarvis"
export JARVIS_PERMISSIONS_PATH=/usr/local/lib/jarvis/permissions.toml
JARVIS_BRIDGE_TOKEN="$(cat "$SECRET")" exec /usr/local/bin/jarvis-body.real
EOF
chmod +x "$BIN_DIR/jarvis" "$BIN_DIR/jarvis-body"

cat > "$BIN_DIR/jarvis-doctor" <<'EOF'
#!/usr/bin/env bash
exec /usr/local/lib/jarvis/brain/.venv/bin/python /usr/local/lib/jarvis/scripts/jarvis_doctor.py "$@"
EOF
chmod +x "$BIN_DIR/jarvis-doctor"

echo "==> Creating DEBIAN control file"
cat > "$DEBIAN_DIR/control" <<EOF
Package: jarvis
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Maintainer: Jarvis <jarvis@localhost>
Description: Local AI voice assistant that controls your computer
 Jarvis runs fully on the customer's own computer — no cloud, no server.
 It consists of a Rust body (desktop control, safety gate) and a Python
 brain (thinking, tool calling, memory) connected by a localhost WebSocket.
Depends: libc6, libasound2, libxdo-dev, at-spi2-core, curl
EOF

cat > "$DEBIAN_DIR/postinst" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

echo "Running Jarvis post-install setup..."

# Create the Python environment. User data is created on first run, not as root.
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
(cd /usr/local/lib/jarvis/brain && UV_PYTHON_INSTALL_DIR=/usr/local/lib/jarvis/python uv sync --frozen)

# Install Ollama if missing
if ! command -v ollama >/dev/null 2>&1; then
    echo "Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
fi

# Run first_run to pull models for this hardware tier
if [[ -f /usr/local/lib/jarvis/brain/jarvis/system/first_run.py ]]; then
    echo "Pulling AI models for this hardware tier..."
    (cd /usr/local/lib/jarvis/brain && .venv/bin/python -m jarvis.system.first_run) || true
fi

echo "Jarvis post-install setup complete."
EOF
chmod +x "$DEBIAN_DIR/postinst"

cat > "$DEBIAN_DIR/prerm" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

# Stop the systemd user service if running
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user stop jarvis.service 2>/dev/null || true
    systemctl --user disable jarvis.service 2>/dev/null || true
fi
EOF
chmod +x "$DEBIAN_DIR/prerm"

echo "==> Building .deb package"
if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --build "$DEB_DIR" "$ROOT_DIR/installer/linux/jarvis_${VERSION}_${ARCH}.deb"
    echo "==> .deb package created: installer/linux/jarvis_${VERSION}_${ARCH}.deb"
else
    echo "WARNING: dpkg-deb not found. Package directory is at $DEB_DIR"
    echo "Install dpkg-dev to build the .deb: sudo apt-get install dpkg-dev"
fi

echo "==> Build complete."