#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time system setup: sets the time zone to UTC (the instrument runs and records UTC
# throughout), caps service stop timeouts at 10 s, disables the
# stock-image services CANARY doesn't use (Node-RED, code-server), which
# were holding up shutdown, and installs the shutdown hook that makes a
# power-off cut the PMIC's power, and the service that creates the system ID and
# sets the hostname from the WiFi dongle's MAC address (issue #36), and the boot log service
# (issue #25). Idempotent.
# Run on the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "  - installing /etc/systemd/system.conf.d/90-canary-stop-timeout.conf"
mkdir -p /etc/systemd/system.conf.d
install -m 0644 "$DIR/90-canary-stop-timeout.conf" /etc/systemd/system.conf.d/90-canary-stop-timeout.conf
echo "  - re-reading the manager configuration"
systemctl daemon-reexec
echo "  - setting the time zone to UTC (the instrument runs and records UTC) and the RTC to UTC"
timedatectl set-timezone Etc/UTC
timedatectl set-local-rtc 0
echo "  - disabling unused services"
for unit in nodered.service code-server@canary.service; do
	if systemctl cat "$unit" >/dev/null 2>&1; then
		systemctl disable --now "$unit"
	else
		echo "$unit not present, skipping"
	fi
done
echo "  - installing the PMIC power-off shutdown hook"
mkdir -p /usr/lib/systemd/system-shutdown
install -m 0755 "$DIR/canary-pmic-off" /usr/lib/systemd/system-shutdown/canary-pmic-off
echo "  - installing the system ID and hostname service (canary-identity)"
install -m 0755 "$DIR/canary-identity" /usr/local/sbin/canary-identity
install -m 0644 "$DIR/canary-identity.service" /etc/systemd/system/canary-identity.service
systemctl daemon-reload
systemctl enable canary-identity.service
if [ -e /sys/class/net/wlan0 ]; then
	/usr/local/sbin/canary-identity wlan0
else
	echo "wlan0 is not present: the system ID and hostname are set when the dongle first appears"
fi
echo "  - installing the boot log service (canary-bootlog)"
mkdir -p /usr/local/lib/canary
for f in bootlog.py sensors.py identity.py battery.py; do
	install -m 0644 "$DIR/../canary/$f" "/usr/local/lib/canary/$f"
done
install -m 0644 "$DIR/canary-bootlog.service" /etc/systemd/system/canary-bootlog.service
systemctl daemon-reload
systemctl enable canary-bootlog.service
systemctl restart canary-bootlog.service
echo "canary-bootlog: $(systemctl is-active canary-bootlog.service); the record is in /var/lib/canary/boot.log"
echo "stop timeout: $(systemctl show -p DefaultTimeoutStopUSec)"
echo "  - trimming the stock image (issue #38; undo with untrim.sh)"
"$DIR/trim.sh"
