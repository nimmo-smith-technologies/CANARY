#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Sync src/ to the PocketBeagle 2 for on-board building/testing.
# Override the target with CANARY_BOARD, e.g.:
#   CANARY_BOARD=canary@192.168.1.42 src/scripts/deploy.sh

set -euo pipefail

BOARD="${CANARY_BOARD:-canary@192.168.7.2}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="~/canary-src/"

rsync -avz --delete --exclude scripts/ "$SRC_DIR/" "$BOARD:$DEST"
