#!/usr/bin/env bash
# Install the vibration server on this Raspberry Pi. Run ON THE PI, from the
# cloned repository, as your normal user (not root). Safe to run again.
#
#   git clone <this repository> ~/hat_vibs
#   cd ~/hat_vibs
#   bash install.sh
#
# It installs the MCC DAQ HAT library, a Python environment in .venv, and two
# systemd services that start at every boot:
#   hat-vibs.service       the capture server on TCP port 5001
#   hat-vibs-mdns.service  the network name powersyourteam.local
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
    echo "Run this as your normal user, not with sudo. It asks for sudo when needed." >&2
    exit 1
fi

REPO="$(cd "$(dirname "$0")" && pwd)"
RUN_USER="$(id -un)"
if [[ "$REPO" == *" "* ]]; then
    echo "The install path must not contain spaces: $REPO" >&2
    exit 1
fi

echo "==> System packages"
sudo apt-get update
sudo apt-get install -y git python3-venv avahi-utils

echo "==> MCC DAQ HAT library"
if ! command -v daqhats_list_boards >/dev/null; then
    [[ -d "$HOME/daqhats" ]] || git clone https://github.com/mccdaq/daqhats.git "$HOME/daqhats"
    (cd "$HOME/daqhats" && sudo ./install.sh)
fi
sudo daqhats_read_eeproms
daqhats_list_boards || true

echo "==> Python environment"
[[ -x "$REPO/.venv/bin/python" ]] || python3 -m venv "$REPO/.venv"
"$REPO/.venv/bin/pip" install -q --upgrade pip
"$REPO/.venv/bin/pip" install -q -r "$REPO/requirements.txt"

echo "==> Services"
chmod +x "$REPO/deploy/publish_mdns.sh"
sudo tee /etc/systemd/system/hat-vibs.service >/dev/null <<UNIT
[Unit]
Description=MCC 172 hat vibration server (TCP 5001)
Wants=network-online.target
After=network-online.target

[Service]
User=$RUN_USER
WorkingDirectory=$REPO
ExecStart=$REPO/.venv/bin/python hat_server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo tee /etc/systemd/system/hat-vibs-mdns.service >/dev/null <<UNIT
[Unit]
Description=Publish powersyourteam.local for the hat vibration server
Wants=network-online.target
After=avahi-daemon.service network-online.target

[Service]
ExecStart=$REPO/deploy/publish_mdns.sh
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable hat-vibs.service hat-vibs-mdns.service
sudo systemctl restart hat-vibs.service hat-vibs-mdns.service

echo "==> Waiting for the server to start (the sensor supply settles for a few seconds)"
sleep 10
systemctl is-active hat-vibs.service hat-vibs-mdns.service || {
    echo "A service is not running. See: journalctl -u hat-vibs -n 30" >&2
    exit 1
}
echo
echo "Installed. Next, turn on the Wi-Fi hotspot so a phone can connect:"
echo "  bash deploy/setup_hotspot.sh <password> [network-name]"
