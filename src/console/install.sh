#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup: automatic login as canary on the debug UART, so the board
# can be reached over a USB-TTL cable when there's no USB or network link
# (see docs/troubleshooting.md). Idempotent. Run on the board itself, as root:
#     sudo ./install.sh
# Takes effect immediately; no reboot needed.

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DROPIN=/etc/systemd/system/serial-getty@ttyS2.service.d

echo "[1/3] installing $DROPIN/autologin.conf"
mkdir -p "$DROPIN"
install -m 0644 "$DIR/autologin.conf" "$DROPIN/autologin.conf"
echo "[2/3] reloading systemd"
systemctl daemon-reload
echo "[3/3] restarting serial-getty@ttyS2"
systemctl restart serial-getty@ttyS2.service
sleep 2
echo "serial-getty@ttyS2: $(systemctl is-active serial-getty@ttyS2.service)"
