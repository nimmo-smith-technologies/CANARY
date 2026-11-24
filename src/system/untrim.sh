#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Undoes trim.sh (issue #38): removes the journal and LLMNR settings, re-enables what it disabled, and sets the graphical
# target again. Run on the board, as root:
#     sudo ./untrim.sh

set -euo pipefail

rm -f /etc/systemd/journald.conf.d/canary.conf /etc/systemd/resolved.conf.d/canary.conf
rm -f /etc/systemd/system/bb-usb-gadgets.service.d/canary-host.conf /etc/systemd/system/serial-getty@ttyGS0.service.d/canary-host.conf
systemctl daemon-reload
systemctl restart systemd-journald systemd-resolved
for unit in cockpit.socket gpsd.socket bluetooth.service unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer \
		dpkg-db-backup.timer man-db.timer e2scrub_all.timer e2scrub_reap.service ufw.service wtmpdb-update-boot.service \
		console-setup.service keyboard-setup.service getty@tty1.service; do
	if systemctl list-unit-files "$unit" 2>/dev/null | grep -q "^$unit"; then
		systemctl enable "$unit" || true
	fi
done
systemctl set-default graphical.target
echo "untrim: done (the units that were running are enabled again and start at the next boot)"
