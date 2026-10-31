#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Installs a prebuilt out-of-tree driver for an RTL8188EUS WiFi dongle (USB ID
# 0bda:8179), which the kernel's own rtl8xxxu driver cannot run as an access
# point. The module is built for one exact kernel; this script refuses a module
# whose vermagic does not match the running kernel. Run once on the board, as
# root, after provision.sh and before the reboot that provision.sh asks for
# (after that reboot the USB-C port is in host mode and the tether is gone):
#     sudo ~/canary-src/wifi/install-driver.sh ~/8188eu.ko
# If FILE.sha256 sits next to the module, the checksum is verified first.
# Idempotent. Dongles driven by the kernel (for example RTL8822BU) need none of this.

set -euo pipefail

MOD="${1:-}"
[ -n "$MOD" ] || { echo "usage: sudo $0 PATH/TO/8188eu.ko" >&2; exit 2; }
[ -f "$MOD" ] || { echo "no such file: $MOD" >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "run as root: sudo $0 $MOD" >&2; exit 2; }

KVER="$(uname -r)"
MODINFO="$(command -v modinfo || echo /usr/sbin/modinfo)"

if [ -f "$MOD.sha256" ]; then
	echo "  - checking $MOD against $MOD.sha256"
	want="$(cut -d' ' -f1 "$MOD.sha256")"
	have="$(sha256sum "$MOD" | cut -d' ' -f1)"
	[ "$want" = "$have" ] || { echo "checksum mismatch: the file is damaged or not the published one" >&2; exit 1; }
fi

built_for="$("$MODINFO" -F vermagic "$MOD" 2>/dev/null | cut -d' ' -f1 || true)"
[ -n "$built_for" ] || { echo "$MOD is not a kernel module" >&2; exit 1; }
if [ "$built_for" != "$KVER" ]; then
	echo "this module was built for kernel $built_for; the board runs $KVER." >&2
	echo "A module loads only on the kernel it was built for. Use the release built for $KVER, or rebuild from source." >&2
	exit 1
fi
[ "$("$MODINFO" -F name "$MOD")" = 8188eu ] || { echo "$MOD is not the 8188eu module" >&2; exit 1; }

echo "  - installing the module for $KVER"
install -D -m 0644 "$MOD" "/lib/modules/$KVER/updates/8188eu.ko"
echo "  - keeping rtl8xxxu off this dongle (it claims the same USB ID)"
cat > /etc/modprobe.d/canary-8188eu.conf <<'EOF'
# Written by src/wifi/install-driver.sh: the out-of-tree 8188eu module drives the RTL8188EUS dongle as an access point.
blacklist rtl8xxxu
EOF
depmod -a "$KVER"

if lsmod | grep -q '^rtl8xxxu'; then
	echo "  - unloading rtl8xxxu"
	systemctl stop canary-ap.service 2>/dev/null || true
	rmmod rtl8xxxu
fi
if lsusb 2>/dev/null | grep -q '0bda:8179'; then
	echo "  - dongle present: loading 8188eu and starting the access point"
	modprobe 8188eu
	sleep 3
	systemctl restart canary-ap.service 2>/dev/null || true
	echo "8188eu loaded: $(lsmod | grep -c '^8188eu'); canary-ap: $(systemctl is-active canary-ap.service 2>/dev/null || true)"
else
	echo "  - no RTL8188EUS dongle plugged in: the module loads when it is"
fi
echo "Installed. The module is for kernel $KVER only and must be reinstalled if the kernel changes."
