#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup of the low-battery monitor (issue #25): installs the monitor,
# its systemd service, and the polkit rule that lets the canary user power the
# board off without a password. An existing /etc/canary/battery.conf (with its
# calibration) is kept. Idempotent. Run on the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="$DIR/../canary"

echo "  - installing the monitor, its service and the polkit rule"
mkdir -p /usr/local/lib/canary /etc/canary
install -m 0644 "$CODE/battery.py" /usr/local/lib/canary/battery.py
install -m 0644 "$DIR/canary-battery.service" /etc/systemd/system/canary-battery.service
install -m 0644 "$DIR/49-canary-power.rules" /etc/polkit-1/rules.d/49-canary-power.rules
install -m 0644 "$DIR/canary-laser-safe.service" /etc/systemd/system/canary-laser-safe.service
if [ ! -f /etc/canary/battery.conf ]; then
	install -m 0644 "$DIR/battery.conf" /etc/canary/battery.conf
	echo "  - created /etc/canary/battery.conf with the defaults"
else
	echo "  - kept the existing /etc/canary/battery.conf"
fi
echo "  - enabling and starting canary-battery"
systemctl daemon-reload
systemctl enable canary-battery.service
systemctl restart canary-battery.service
echo "  - enabling the laser safe-state unit (runs once at boot)"
systemctl enable canary-laser-safe.service
sleep 2
echo "canary-battery: $(systemctl is-active canary-battery.service)"
