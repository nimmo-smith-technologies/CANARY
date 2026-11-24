#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Trims the stock image of what the instrument does not use (issue #38): services that are not needed or that expose the
# instrument on its WiFi, and the unlimited journal. Only the safe items from the audit; nothing is uninstalled, so
# everything is reversible with untrim.sh. The USB gadget services are switched off only in the boot entry where USB0 is a host (the
# tether entry keeps them). The boot entries and packages are handled by tidy-boot.py and purge-packages.sh; the
# services the instrument runs are left alone. Idempotent. Run on the board, as root (called by install.sh):
#     sudo ./trim.sh
#     DRY_RUN=1 ./trim.sh        # prints what it would do, and needs no root

set -euo pipefail

DRY_RUN="${DRY_RUN:-0}"
run() {
	if [ "$DRY_RUN" = 1 ]; then echo "    would run: $*"; else "$@"; fi
}
have() { systemctl list-unit-files "$1" 2>/dev/null | grep -q "^$1"; }

echo "  - journal limited to 200 MB"
run mkdir -p /etc/systemd/journald.conf.d
if [ "$DRY_RUN" = 1 ]; then
	echo "    would write /etc/systemd/journald.conf.d/canary.conf: SystemMaxUse=200M"
else
	printf '# SPDX-License-Identifier: GPL-3.0-or-later\n[Journal]\nSystemMaxUse=200M\n' > /etc/systemd/journald.conf.d/canary.conf
fi
run systemctl restart systemd-journald
run journalctl --vacuum-size=200M

echo "  - LLMNR off (name resolution on the WiFi is mDNS from avahi; LLMNR listened on every interface)"
run mkdir -p /etc/systemd/resolved.conf.d
if [ "$DRY_RUN" = 1 ]; then
	echo "    would write /etc/systemd/resolved.conf.d/canary.conf: LLMNR=no"
else
	printf '# SPDX-License-Identifier: GPL-3.0-or-later\n[Resolve]\nLLMNR=no\n' > /etc/systemd/resolved.conf.d/canary.conf
fi
run systemctl restart systemd-resolved

echo "  - services off (not used here; nothing is uninstalled)"
for unit in cockpit.socket gpsd.socket bluetooth.service unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer \
		dpkg-db-backup.timer man-db.timer e2scrub_all.timer e2scrub_reap.service ufw.service wtmpdb-update-boot.service \
		console-setup.service keyboard-setup.service getty@tty1.service; do
	if have "$unit"; then
		echo "    $unit: $(systemctl is-enabled "$unit" 2>&1 | head -1) -> disabled"
		run systemctl disable --now "$unit"
	fi
done

echo "  - USB gadget services off where USB0 is a host (kernel command line canary.usb=host, set by tidy-boot.py)"
for unit in bb-usb-gadgets.service serial-getty@ttyGS0.service; do
	run mkdir -p "/etc/systemd/system/$unit.d"
	if [ "$DRY_RUN" = 1 ]; then
		echo "    would write /etc/systemd/system/$unit.d/canary-host.conf"
	else
		printf '# SPDX-License-Identifier: GPL-3.0-or-later\n# Not in the boot entry where USB0 is a host (the WiFi dongle): there the gadget cannot work.\n[Unit]\nConditionKernelCommandLine=!canary.usb=host\n' > "/etc/systemd/system/$unit.d/canary-host.conf"
	fi
done
run systemctl daemon-reload

echo "  - default target multi-user (no display is fitted)"
run systemctl set-default multi-user.target

echo "trim: done"
if [ "$DRY_RUN" != 1 ]; then
	for unit in canary-web canary-ap canary-battery; do
		echo "  $unit: $(systemctl is-active $unit 2>&1 | head -1)"
	done
fi
