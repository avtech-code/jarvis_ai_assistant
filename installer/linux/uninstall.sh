#!/usr/bin/env bash
# Uninstall Jarvis from Linux.
#
# Removes the program but asks before deleting the user's data
# (models, memory database, workspace files, bridge secret).
set -euo pipefail

JARVIS_LIB_DIR="/usr/local/lib/jarvis"
BIN_DIR="/usr/local/bin"
SYSTEMD_DIR="$HOME/.config/systemd/user"
DATA_DIR="$HOME/.jarvis"

echo "==> Jarvis uninstaller"

# Stop and disable the systemd user service
if command -v systemctl >/dev/null 2>&1; then
    echo "==> Stopping Jarvis service"
    systemctl --user stop jarvis.service 2>/dev/null || true
    systemctl --user disable jarvis.service 2>/dev/null || true
    rm -f "$SYSTEMD_DIR/jarvis.service"
    systemctl --user daemon-reload 2>/dev/null || true
fi

# Remove program files
echo "==> Removing program files"
rm -f "$BIN_DIR/jarvis" "$BIN_DIR/jarvis-body" "$BIN_DIR/jarvis-body.real" "$BIN_DIR/jarvis-doctor"
rm -rf "$JARVIS_LIB_DIR"

# Ask before deleting user data
echo ""
echo "==> User data found at: $DATA_DIR"
echo "    This includes:"
echo "      - data/ (memory database, bridge secret, logs)"
echo "      - workspace/ (generated project files)"
echo "      - config/ (settings, permissions)"
echo ""
read -p "Delete all user data? This cannot be undone. (yes/no): " -r
if [[ "$REPLY" == "yes" ]]; then
    echo "Deleting user data..."
    rm -rf "$DATA_DIR"
    echo "User data deleted."
else
    echo "User data preserved at $DATA_DIR"
fi

echo ""
echo "==> Jarvis uninstalled."
echo "    To reinstall, run the .deb package again."
