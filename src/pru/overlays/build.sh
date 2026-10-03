#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Compile a .dtso overlay against TI/BeagleBoard's pinmux headers, already
# present on the board's OS image at DTB_REPO. Run on the board itself.
#
# Usage: ./build.sh <name.dtso>   (produces <name>.dtbo alongside it)

set -euo pipefail

SRC="${1:?usage: build.sh <name.dtso>}"
OUT="${SRC%.dtso}.dtbo"
DTB_REPO="/opt/source/dtb-6.12-Beagle"

# Private temp file: a fixed /tmp path breaks when two users build the same
# overlay (root can't overwrite another user's file in the sticky /tmp).
PRE="$(mktemp)"
trap 'rm -f "$PRE"' EXIT

cpp -nostdinc \
	-I"$DTB_REPO/include" \
	-I"$DTB_REPO/src/arm64/ti" \
	-undef -D__DTS__ -x assembler-with-cpp \
	-o "$PRE" "$SRC"

dtc -@ -O dtb -o "$OUT" -b 0 -i "$DTB_REPO/src/arm64/ti" "$PRE"

echo "Built $OUT"
