#!/usr/bin/env bash
# Deploy the hat server to the Pi and (re)start its systemd units. Safe to run repeatedly.
# Usage: bash deploy/deploy.sh [user@host]   (default pi@raspberrypi.local)
set -euo pipefail

HOST="${1:-pi@raspberrypi.local}"
cd "$(dirname "$0")/.."

RSYNC=(rsync -a --exclude __pycache__)

ssh "$HOST" 'mkdir -p ~/hat_vibs/hat_vibs ~/hat_vibs/tools ~/hat_vibs/deploy'
# --delete only inside ~/hat_vibs/hat_vibs/, never on the home directory.
"${RSYNC[@]}" --delete hat_vibs/ "$HOST:hat_vibs/hat_vibs/"
"${RSYNC[@]}" tools/ "$HOST:hat_vibs/tools/"
"${RSYNC[@]}" deploy/ "$HOST:hat_vibs/deploy/"
"${RSYNC[@]}" hat_server.py requirements.txt calibration.json "$HOST:hat_vibs/"

ssh "$HOST" 'set -e
cd ~/hat_vibs
~/hatenv/bin/pip install -q -r requirements.txt
command -v avahi-publish >/dev/null || sudo apt-get install -y avahi-utils
chmod +x deploy/publish_mdns.sh
sudo cp deploy/hat-vibs.service deploy/hat-vibs-mdns.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable hat-vibs.service hat-vibs-mdns.service
sudo systemctl restart hat-vibs.service hat-vibs-mdns.service
sleep 2
systemctl is-active hat-vibs.service hat-vibs-mdns.service'
