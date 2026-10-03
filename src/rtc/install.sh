#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup for the DS3231 RTC (issue #13): builds and installs the
# device-tree overlay (reusing the PRU overlay tooling), and installs the
# udev rule plus the canary-rtc helper that loads the system clock from the
# chip at boot. Idempotent. Run on the board itself, as root:
#     sudo ./install.sh
# A reboot is needed to apply the overlay. After it, once, with the system
# clock known-good:  sudo canary-rtc set

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OVERLAYS="$DIR/../pru/overlays"

"$OVERLAYS/build.sh" "$DIR/canary-rtc.dtso"
python3 "$OVERLAYS/install.py" "$DIR/canary-rtc.dtbo"

install -m 0755 "$DIR/canary-rtc" /usr/local/sbin/canary-rtc
install -m 0644 "$DIR/canary-rtc-load.service" /etc/systemd/system/canary-rtc-load.service
install -m 0644 "$DIR/87-canary-rtc.rules" /etc/udev/rules.d/87-canary-rtc.rules
systemctl daemon-reload
udevadm control --reload-rules
echo "Installed canary-rtc, canary-rtc-load.service and the udev rule"
echo "Reboot to apply the overlay, then run once: sudo canary-rtc set"
