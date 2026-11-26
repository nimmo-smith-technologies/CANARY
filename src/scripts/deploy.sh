#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Sync src/ to the PocketBeagle 2 for on-board building/testing, and the default
# branding files from docs/branding, then restart the web interface if it runs.
# The default target is the board's WiFi access point address. A board that
# has not been provisioned yet has no access point: override the target with
# CANARY_BOARD to use the USB tether (or any other address), e.g.:
#   CANARY_BOARD=canary@192.168.7.2 src/scripts/deploy.sh

set -euo pipefail

BOARD="${CANARY_BOARD:-canary@192.168.4.1}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="~/canary-src/"

# Build products made on the board (firmware, overlays) and the branding files below
# are protected from --delete.
rsync -avz --delete --exclude scripts/ \
	--filter='P *.out' --filter='P *.obj' --filter='P *.dtbo' --filter='P /branding/' \
	"$SRC_DIR/" "$BOARD:$DEST"

# The default logo, home-screen icon and trademark notice live only in docs/branding; the web interface
# reads them from ~/canary-src/branding on the board (src/canary/web/branding.py).
rsync -avz --delete --include='canary-logo.svg' --include='apple-touch-icon.png' --include='notice.txt' --exclude='*' \
	"$SRC_DIR/../docs/branding/" "$BOARD:${DEST}branding/"

# The web interface runs from the deployed tree, so restart it to load the new code. The
# canary user may do that without a password once web/install.sh has installed its polkit
# rule; until then (or if the service is not installed) this only prints a note.
if ssh -o ConnectTimeout=10 "$BOARD" 'systemctl is-active --quiet canary-web'; then
	if ssh -o ConnectTimeout=10 "$BOARD" 'systemctl --no-ask-password restart canary-web' 2>/dev/null; then
		echo "canary-web restarted"
	else
		echo "canary-web not restarted (needs web/install.sh once for the polkit rule): sudo systemctl restart canary-web"
	fi
fi
