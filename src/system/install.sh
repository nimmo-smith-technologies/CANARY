#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time system setup: caps service stop timeouts at 10 s, disables the
# stock-image services CANARY doesn't use (Node-RED, code-server), which
# were holding up shutdown, and installs the shutdown hook that makes a
# power-off cut the PMIC's power. Idempotent. Run on the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/4] installing /etc/systemd/system.conf.d/90-canary-stop-timeout.conf"
mkdir -p /etc/systemd/system.conf.d
install -m 0644 "$DIR/90-canary-stop-timeout.conf" /etc/systemd/system.conf.d/90-canary-stop-timeout.conf
echo "[2/4] re-reading the manager configuration"
systemctl daemon-reexec
echo "[3/4] disabling unused services"
for unit in nodered.service code-server@canary.service; do
	if systemctl cat "$unit" >/dev/null 2>&1; then
		systemctl disable --now "$unit"
	else
		echo "$unit not present, skipping"
	fi
done
echo "[4/4] installing the PMIC power-off shutdown hook"
mkdir -p /usr/lib/systemd/system-shutdown
install -m 0755 "$DIR/canary-pmic-off" /usr/lib/systemd/system-shutdown/canary-pmic-off
echo "stop timeout: $(systemctl show -p DefaultTimeoutStopUSec)"
