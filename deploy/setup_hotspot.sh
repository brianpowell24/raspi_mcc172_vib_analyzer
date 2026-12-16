#!/usr/bin/env bash
# Turn the Pi's Wi-Fi (wlan0) into its own access point, so a laptop, tablet or
# phone can join the Pi directly with no router. Runs ON THE PI. Safe to repeat.
#
# Usage:  bash setup_hotspot.sh <password> [ssid] [channel]   (password: 8-63 characters)
#         channel: 1, 6 or 11. Left out, the script scans and takes the one with
#         the fewest other networks on it. Run it again at the plant to re-pick.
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

PSK="${1:?usage: setup_hotspot.sh <password> [ssid] [channel]}"
SSID="${2:-PowerPocketAnalyzer}"
CHANNEL="${3:-}"
if [[ -n "$CHANNEL" && ! "$CHANNEL" =~ ^(1|6|11)$ ]]; then
    echo "channel must be 1, 6 or 11" >&2
    exit 1
fi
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

# Pick the least crowded of the three channels that do not overlap. Each network
# seen counts against the channel nearest to it. The scan must run before the
# hotspot takes wlan0; if it sees nothing, channel 6 is kept.
if [[ -z "$CHANNEL" ]]; then
    sudo nmcli radio wifi on
    sudo nmcli connection down "$NAME" 2>/dev/null || true
    sudo nmcli device wifi rescan ifname "$IFACE" 2>/dev/null || true
    sleep 4
    CHANNEL="$(nmcli -t -f CHAN device wifi list ifname "$IFACE" 2>/dev/null | awk '
        $1 >= 1 && $1 <= 14 { if ($1 <= 3) n[1]++; else if ($1 <= 8) n[6]++; else n[11]++ }
        END { best = 6; for (c = 1; c <= 11; c += 5) if (n[c] + 0 < n[best] + 0) best = c; print best }')"
    CHANNEL="${CHANNEL:-6}"
fi
echo "hotspot channel: $CHANNEL"

sudo nmcli connection delete "$NAME" 2>/dev/null || true
sudo nmcli connection add type wifi ifname "$IFACE" con-name "$NAME" ssid "$SSID" \
    connection.autoconnect yes connection.autoconnect-priority 100 \
    802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel "$CHANNEL" \
    802-11-wireless.powersave 2 \
    wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.psk "$PSK" \
    ipv4.method shared ipv4.addresses "$ADDR" ipv6.method disabled

sudo nmcli radio wifi on
sudo nmcli connection up "$NAME"
sleep 3
nmcli -t -f DEVICE,STATE,CONNECTION device | grep "^$IFACE"
ip -4 -br addr show "$IFACE"
