#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Installs the acquisition service template (issue #31). It is not enabled or started: the web interface starts it at the
# chosen rate. The polkit rule that lets the canary user start and stop its instances is installed with the web
# interface (src/web/install.sh). Idempotent. Run on the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "  - installing the canary-acquisition@ service template (not enabled)"
install -m 0644 "$DIR/canary-acquisition@.service" "/etc/systemd/system/canary-acquisition@.service"
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/canary-acquisition@.service 2>&1 | grep -v "^$" || true
echo "canary-acquisition@: installed, $(systemctl is-enabled canary-acquisition@5.service 2>&1 | head -1)"
