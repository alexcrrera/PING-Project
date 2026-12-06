#!/usr/bin/env bash
# Observe from the Pi without sending traffic or changing Wi-Fi settings.
export LC_ALL=C
wifiDevice=${1:-wlan0}
for tool in nmcli iw ip; do
    if ! command -v "$tool" >/dev/null; then
        echo "Missing command: $tool" >&2
        exit 1
    fi
done
ip link show dev "$wifiDevice" >/dev/null || exit 1

lastUuid=""
endTime=$((SECONDS + 300))
while (( SECONDS < endTime )); do
    profileUuid=$(nmcli -g GENERAL.CON-UUID device show "$wifiDevice")
    if [[ -n "$profileUuid" && "$profileUuid" != "--" && "$profileUuid" != "$lastUuid" ]]; then
        nmcli -f connection.id,connection.autoconnect,connection.autoconnect-retries,802-11-wireless.powersave \
            connection show uuid "$profileUuid"
    fi
    lastUuid=$profileUuid

    state=$(nmcli -g GENERAL.STATE device show "$wifiDevice")
    powerSave=$(iw dev "$wifiDevice" get power_save 2>/dev/null) || powerSave="Power save: unknown"
    signal=$(iw dev "$wifiDevice" link | awk '$1 == "signal:" {print $2, $3}')
    ipv4=$(ip -4 -o addr show dev "$wifiDevice" scope global | awk 'NR == 1 {print $4}')
    powerFlags=$(vcgencmd get_throttled 2>/dev/null) || powerFlags="throttled=unavailable"
    printf '%s | %s | %s | signal=%s | IPv4=%s | %s\n' \
        "$(date -Is)" "$state" "$powerSave" "${signal:-unavailable}" "${ipv4:-none}" "$powerFlags"
    sleep 3
done
