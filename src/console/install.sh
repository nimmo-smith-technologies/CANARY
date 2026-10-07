#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup: automatic login as canary on the debug UART, so the board
# can be reached over a USB-TTL cable when there's no USB or network link
# (see docs/troubleshooting.md), and a login-shell script that turns off
# XON/XOFF flow control on that UART (issue #34). Idempotent. Run on the board
# itself, as root:
#     sudo ./install.sh
# Takes effect at the next boot; the getty is deliberately not restarted.

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DROPIN=/etc/systemd/system/serial-getty@ttyS2.service.d

echo "  - installing $DROPIN/autologin.conf"
mkdir -p "$DROPIN"
install -m 0644 "$DIR/autologin.conf" "$DROPIN/autologin.conf"
echo "  - installing /etc/profile.d/canary-console-noflow.sh"
install -m 0644 "$DIR/canary-console-noflow.sh" /etc/profile.d/canary-console-noflow.sh
echo "  - reloading systemd"
systemctl daemon-reload
echo "serial-getty@ttyS2 is not restarted: it applies from the next boot (restarting it hangs up a console session, and the script itself if it runs on that console)"
