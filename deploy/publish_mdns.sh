#!/bin/bash
# Publish powersyourteam.local for this Pi's first IPv4 address, and republish
# within INTERVAL seconds when that address changes (e.g. Ethernet unplugged,
# Wi-Fi takes over) or the publisher dies. Run by hat-vibs-mdns.service.
# The address and publish commands can be replaced through the environment so
# the logic can be tested without touching the network.
NAME="${MDNS_NAME:-powersyourteam.local}"
INTERVAL="${MDNS_INTERVAL:-10}"
ADDR_CMD="${MDNS_ADDR_CMD:-hostname -I}"
PUBLISH_CMD="${MDNS_PUBLISH_CMD:-avahi-publish -a -R}"

child=""
current="(none)"  # differs from any address, so the first pass always reports

stop_child() {
    if [ -n "$child" ]; then
        kill "$child" 2>/dev/null
        wait "$child" 2>/dev/null
        child=""
    fi
}
trap 'stop_child; exit 0' TERM INT
trap stop_child EXIT

first_ipv4() {
    $ADDR_CMD 2>/dev/null | tr ' ' '\n' \
        | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1
}

while true; do
    addr="$(first_ipv4)"
    if [ -n "$child" ] && ! kill -0 "$child" 2>/dev/null; then
        echo "publisher for $current exited; republishing"
        child=""
        current=""
    fi
    if [ "$addr" != "$current" ]; then
        stop_child
        current="$addr"
        if [ -n "$addr" ]; then
            echo "publishing $NAME -> $addr"
            $PUBLISH_CMD "$NAME" "$addr" &
            child=$!
        else
            echo "no IPv4 address yet; waiting"
        fi
    fi
    sleep "$INTERVAL" &
    wait $!
done
