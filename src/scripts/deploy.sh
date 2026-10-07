#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Sync src/ to the PocketBeagle 2 for on-board building/testing.
# The default target is the board's WiFi access point address. A board that
# has not been provisioned yet has no access point: override the target with
# CANARY_BOARD to use the USB tether (or any other address), e.g.:
#   CANARY_BOARD=canary@192.168.7.2 src/scripts/deploy.sh

set -euo pipefail

BOARD="${CANARY_BOARD:-canary@192.168.4.1}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="~/canary-src/"

# Build products made on the board (firmware, overlays) are protected from --delete.
rsync -avz --delete --exclude scripts/ \
	--filter='P *.out' --filter='P *.obj' --filter='P *.dtbo' \
	"$SRC_DIR/" "$BOARD:$DEST"
