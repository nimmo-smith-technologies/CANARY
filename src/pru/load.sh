#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Load and start PRU firmware via remoteproc. Run on the board itself
# (needs root — writes to /lib/firmware and remoteproc sysfs).
#
# Usage: sudo ./load.sh <firmware.out> [remoteprocN]
#   remoteprocN defaults to remoteproc1 (PRU0). PRU1 is remoteproc2.

set -euo pipefail

FW="${1:?usage: load.sh <firmware.out> [remoteprocN]}"
REMOTEPROC="${2:-remoteproc1}"
NAME="canary-$(basename "$FW")"
RPROC="/sys/class/remoteproc/$REMOTEPROC"

mkdir -p /lib/firmware/pru
cp "$FW" "/lib/firmware/pru/$NAME"

# Stop first in case it's already running with different firmware loaded.
echo stop > "$RPROC/state" 2>/dev/null || true

echo "pru/$NAME" > "$RPROC/firmware"
echo start > "$RPROC/state"

echo "Loaded $NAME onto $REMOTEPROC: $(cat "$RPROC/state")"
