#!/usr/bin/env bash
# One-time setup for Raspberry Pi OS / Debian 13 (Trixie). Needs internet this one time only.
#   ./scripts/install_pi.sh             install
#   ./scripts/install_pi.sh --service   also start automatically at boot
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

echo "== Installing system packages (OpenCV, NumPy and Flask come from apt: fast, no compiling)"
sudo apt-get update
sudo apt-get install -y python3-venv python3-opencv python3-numpy python3-flask v4l-utils

echo "== Creating Python environment that can see the system packages"
python3 -m venv --system-site-packages .venv
.venv/bin/python -c "import cv2, numpy, flask; print('OpenCV', cv2.__version__, '| Flask', flask.__version__)"

echo "== Giving user '$USER' permission to use the camera"
sudo usermod -aG video "$USER"

chmod +x run.sh scripts/*.sh

if [ "${1:-}" = "--service" ]; then
  echo "== Installing systemd service"
  sudo tee /etc/systemd/system/parking-monitor.service >/dev/null <<UNIT
[Unit]
Description=Parking Monitor
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
SupplementaryGroups=video
WorkingDirectory=$ROOT/backend
ExecStart=$ROOT/.venv/bin/python app.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
  sudo systemctl daemon-reload
  sudo systemctl enable --now parking-monitor
  echo "Service started. Check it with: sudo systemctl status parking-monitor"
fi

echo
echo "Done. Reboot once so the camera permission applies:  sudo reboot"
echo "Then check the camera:  ls /dev/video*   and start the app:  ./run.sh"
