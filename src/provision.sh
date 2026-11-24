#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Brings a freshly-flashed board to the state CANARY expects, in one command
# (issue #29). Runs each component's own idempotent installer, so it's safe
# to re-run. Run on the board itself, as root, from the deployed tree:
#     sudo ~/canary-src/provision.sh
# A reboot is needed afterwards to apply the device-tree overlays.

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEPS=14
n=0

step() {
	n=$((n + 1))
	echo
	echo "[$n/$STEPS] $1"
}

step "Serial console autologin (src/console)"
"$DIR/console/install.sh"

step "PRU access without sudo (src/pru/udev)"
"$DIR/pru/udev/install.sh"

step "Pin-mux overlays (src/pru/overlays, src/power)"
for dtso in "$DIR"/pru/overlays/*.dtso "$DIR"/power/*.dtso; do
	"$DIR/pru/overlays/build.sh" "$dtso"
	python3 "$DIR/pru/overlays/install.py" "${dtso%.dtso}.dtbo"
done

step "PRU trigger firmware (src/pru)"
owner="$(stat -c %U "$DIR")"
for fw in camera_trigger laser_trigger offset_trigger; do
	echo "  - building $fw"
	runuser -u "$owner" -- make -C "$DIR/pru/$fw" clean >/dev/null
	runuser -u "$owner" -- make -C "$DIR/pru/$fw" >/dev/null
done

step "DS3231 RTC (src/rtc)"
"$DIR/rtc/install.sh"

step "WiFi boot entry with USB0 in host mode (src/wifi)"
"$DIR/pru/overlays/build.sh" "$DIR/wifi/canary-usb0-host.dtso"
python3 "$DIR/pru/overlays/install.py" "$DIR/wifi/canary-usb0-host.dtbo" --label canary-wifi --set-default

step "WiFi access point service (src/wifi)"
"$DIR/wifi/install.sh"

step "Low-battery monitor and power permissions (src/power)"
"$DIR/power/install.sh"

step "System services and shutdown timeout (src/system)"
"$DIR/system/install.sh"

step "Web interface (src/web)"
"$DIR/acquisition/install.sh"
"$DIR/web/install.sh"

step "Status LEDs (src/leds)"
"$DIR/leds/install.sh"

step "Data store and read-only SFTP account (src/data)"
"$DIR/data/install.sh"

step "Boot menu: only the CANARY entries (src/system/tidy-boot.py)"
"$DIR/system/tidy-boot.py"

step "Unused stock packages (src/system/purge-packages.sh)"
"$DIR/system/purge-packages.sh"

echo
echo "Provisioning complete. Reboot to apply the overlays: sudo reboot"
echo "The default boot entry is canary-wifi (USB-C port in host mode, WiFi AP via the dongle); choose canary at the boot menu (serial console) to use the USB tether."
echo "After the reboot, set the RTC once (system clock known-good): sudo canary-rtc set"
