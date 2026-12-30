#!/usr/bin/env bash
set -euo pipefail
conf=/etc/bind/named.conf.options
gateway=${KD240_GATEWAY:?Set KD240_GATEWAY to the shared interface address}
iface=${KD240_INTERFACE:?Set KD240_INTERFACE to the network interface}
[[ $gateway =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ && $iface =~ ^[a-zA-Z0-9_.:-]+$ ]] || exit 2
rule="listen-on { !$gateway; any; };"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
if grep -Fq "$rule" "$conf"; then
    cp "$conf" "$tmp"
else
    if grep -Eq '^[[:space:]]*listen-on[[:space:]]' "$conf"; then echo "Unexpected IPv4 rule. Stopping."; exit 1; fi
    sed "1a\\    $rule" "$conf" > "$tmp"
fi
grep -Fq "$rule" "$tmp"
named-checkconf "$tmp"
if [[ ${1:-} == --check ]]; then diff -u "$conf" "$tmp" | head -8 || true; exit 0; fi
nmcli -g ipv4.method connection show Kria-Shared | grep -qx shared
nmcli -g ipv4.addresses connection show Kria-Shared | grep -Fxq "$gateway/24"
sudo named-checkconf
if ! cmp -s "$conf" "$tmp"; then
    backup="$conf.before-kria.$(date +%s)"
    sudo cp -p "$conf" "$backup"
    echo "Backup: $backup"
    if ! sudo tee "$conf" < "$tmp" >/dev/null || ! sudo named-checkconf || ! sudo systemctl reload named; then
        sudo cp -p "$backup" "$conf"
        sudo systemctl reload named
        echo "Restored original BIND settings."
        exit 1
    fi
fi
sudo nmcli connection up Kria-Shared ifname "$iface"
ip -4 address show dev "$iface"
sudo ss -lunp 'sport = :53 or sport = :67' | grep dnsmasq
