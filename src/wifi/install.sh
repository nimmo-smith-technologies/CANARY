#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup of the CANARY WiFi access point (issues #14, #36): installs
# the AP script, its systemd unit and the network config, turns off iwd (it
# manages wlan0 as a client and conflicts with the AP), and starts the AP if
# the dongle is present. Idempotent; an existing /etc/canary/wifi.conf is kept.
# Run on the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "  - installing canary-ap, canary-ap.service and the network config"
install -m 0755 "$DIR/canary-ap" /usr/local/sbin/canary-ap
install -m 0644 "$DIR/canary-ap.service" /etc/systemd/system/canary-ap.service
install -m 0644 "$DIR/05-canary-ap.network" /etc/systemd/network/05-canary-ap.network
mkdir -p /etc/canary
echo "  - installing the WiFi settings helper (the web page's change of name or passphrase)"
install -m 0755 "$DIR/canary-wifi-apply" /usr/local/sbin/canary-wifi-apply
install -m 0644 "$DIR/canary-wifi-apply.service" /etc/systemd/system/canary-wifi-apply.service
install -d -o canary -g canary -m 0700 /var/lib/canary-wifi
echo "  - reloading systemd and systemd-networkd"
systemctl daemon-reload
networkctl reload
echo "  - turning off iwd (the AP owns wlan0)"
systemctl disable --now iwd.service 2>/dev/null || true
echo "  - enabling canary-ap"
systemctl enable canary-ap.service
if [ -e /sys/class/net/wlan0 ]; then
	echo "  - wlan0 present: starting the access point"
	systemctl restart canary-ap.service
	sleep 3
	echo "canary-ap: $(systemctl is-active canary-ap.service)"
else
	echo "  - wlan0 not present: the access point will start when the dongle appears"
fi
