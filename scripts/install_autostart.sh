#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_DIR="$HOME/.config/systemd/user"
SERVICE_FILE="$SERVICE_DIR/jarvis.service"

chmod +x "$ROOT_DIR/scripts/start_jarvis.sh"
mkdir -p "$SERVICE_DIR"

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Jarvis Local AI Assistant (Brain + Body)
After=network.target sound.target

[Service]
Type=simple
ExecStart=$ROOT_DIR/scripts/start_jarvis.sh
Restart=always
RestartSec=3
Environment=PATH=$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now jarvis.service

echo "Jarvis autostart installed and started!"
echo "Status:  systemctl --user status jarvis.service"
echo "Logs:    journalctl --user -u jarvis.service -f"
echo "Disable: systemctl --user disable --now jarvis.service"
