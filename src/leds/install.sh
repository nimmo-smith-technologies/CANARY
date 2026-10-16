#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Installs and starts the status LED service (issue #35) and its settings file (kept if it exists). Idempotent. Run on
# the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "  - installing the canary-leds service"
mkdir -p /etc/canary
if [ ! -f /etc/canary/leds.conf ]; then
	cat > /etc/canary/leds.conf <<'CONF'
# Status LEDs (issue #35; see canary/leds.py for what each LED shows)
# 1 keeps the camera, WiFi and warning LEDs off while sampling (a fault still shows on the warning LED)
DARK_WHILE_SAMPLING=0
CONF
fi
install -m 0644 "$DIR/canary-leds.service" /etc/systemd/system/canary-leds.service
systemctl daemon-reload
systemctl enable canary-leds.service
systemctl restart canary-leds.service
sleep 2
echo "canary-leds: $(systemctl is-active canary-leds.service)"
