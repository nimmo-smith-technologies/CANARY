#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup so PRU firmware can be loaded (load.sh) without sudo:
# installs the udev rule granting the "gpio" group (canary's group)
# access to the PRU remoteproc sysfs attributes, and makes
# /lib/firmware/pru/ group-writable. Idempotent — safe to re-run.
#
# Run on the board itself, as root: sudo ./install.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cp "$SCRIPT_DIR/85-canary-pru-noroot.rules" /etc/udev/rules.d/
echo "Installed /etc/udev/rules.d/85-canary-pru-noroot.rules"

mkdir -p /lib/firmware/pru
chgrp gpio /lib/firmware/pru
chmod g+w /lib/firmware/pru
# Directory write permission alone doesn't let a non-owner overwrite an
# existing file — fix any firmware already copied in by earlier sudo runs.
find /lib/firmware/pru -mindepth 1 -exec chgrp gpio {} \; -exec chmod g+w {} \;
echo "/lib/firmware/pru (and its contents) are now group-writable (gpio)"

udevadm control --reload-rules
# --action=add is required: the vendor rule's chgrp/chmod RUN+= block is
# gated on ACTION=="add", and plain `udevadm trigger` sends "change" by
# default, which would silently skip it.
udevadm trigger --action=add --subsystem-match=remoteproc
echo "udev rules reloaded and re-triggered (add) for remoteproc devices"

echo "Done. load.sh should now work without sudo."
