#!/usr/bin/env bash
# Turn the Pi's Wi-Fi (wlan0) into its own access point, so a laptop, tablet or
# phone can join the Pi directly with no router. Runs ON THE PI. Safe to repeat.
#
# Usage:  bash setup_hotspot.sh <password> [ssid]     (password: 8-63 characters)
# Undo:   bash setup_hotspot.sh --off
#
# The Pi takes 192.168.2.1, which is already in the desktop app's fallback
# address list, so the app finds the unit even if the mDNS name does not resolve.
# Ethernet (eth0) is not touched. Saved Wi-Fi networks are kept but stop
# auto-joining while the hotspot is on, because wlan0 can do only one at a time.
set -euo pipefail

NAME="hat-hotspot"
IFACE="wlan0"
ADDR="192.168.2.1/24"
SAVED="/etc/hat-vibs-wifi-autoconnect"   # Wi-Fi profiles this script switched off

wifi_profiles() {
    nmcli -t -f NAME,TYPE connection show \
        | awk -F: -v skip="$NAME" '$2 == "802-11-wireless" && $1 != skip {print $1}'
}

if [[ "${1:-}" == "--off" ]]; then
    sudo nmcli connection delete "$NAME" 2>/dev/null || true
    if [[ -f "$SAVED" ]]; then
        while IFS= read -r profile; do
            [[ -n "$profile" ]] && sudo nmcli connection modify "$profile" connection.autoconnect yes || true
        done < "$SAVED"
        sudo rm -f "$SAVED"
    fi
    echo "hotspot removed; saved Wi-Fi networks auto-join again"
    exit 0
fi

PSK="${1:?usage: setup_hotspot.sh <password> [ssid]}"
SSID="${2:-PowerPocketAnalyzer}"
if (( ${#PSK} < 8 || ${#PSK} > 63 )); then
    echo "password must be 8 to 63 characters" >&2
    exit 1
fi

# "shared" mode needs dnsmasq to hand out addresses to the devices that join.
command -v dnsmasq >/dev/null || sudo apt-get install -y dnsmasq-base

# Remember which Wi-Fi profiles auto-joined, then stop them competing for wlan0.
if [[ ! -f "$SAVED" ]]; then
    while IFS= read -r profile; do
        [[ -z "$profile" ]] && continue
        if [[ "$(nmcli -g connection.autoconnect connection show "$profile")" == "yes" ]]; then
            echo "$profile"
        fi
    done < <(wifi_profiles) | sudo tee "$SAVED" >/dev/null
fi
while IFS= read -r profile; do
    [[ -n "$profile" ]] && sudo nmcli connection modify "$profile" connection.autoconnect no
done < "$SAVED"

sudo nmcli connection delete "$NAME" 2>/dev/null || true
sudo nmcli connection add type wifi ifname "$IFACE" con-name "$NAME" ssid "$SSID" \
    connection.autoconnect yes connection.autoconnect-priority 100 \
    802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
    wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.psk "$PSK" \
    ipv4.method shared ipv4.addresses "$ADDR" ipv6.method disabled

sudo nmcli radio wifi on
sudo nmcli connection up "$NAME"
sleep 3
nmcli -t -f DEVICE,STATE,CONNECTION device | grep "^$IFACE"
ip -4 -br addr show "$IFACE"
