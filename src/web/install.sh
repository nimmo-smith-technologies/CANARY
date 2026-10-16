#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup of the web interface (issue #27): the canary-web service, a
# polkit rule that lets the canary user restart it, start and stop sampling and apply a WiFi change without a password (so
# deploy.sh can), and nginx passing port 80 to it in place of the stock default
# page. The stock site
# is kept as /etc/nginx/sites-available/default.canary-orig. Idempotent. Run on
# the board itself, as root:
#     sudo ./install.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITES=/etc/nginx/sites-available
ENABLED=/etc/nginx/sites-enabled

echo "  - installing the canary-web service and the polkit rule (restart canary-web, start and stop sampling, apply a WiFi change)"
install -m 0644 "$DIR/49-canary-services.rules" /etc/polkit-1/rules.d/49-canary-services.rules
install -m 0644 "$DIR/canary-web.service" /etc/systemd/system/canary-web.service
systemctl daemon-reload
systemctl enable canary-web.service
systemctl restart canary-web.service

echo "  - pointing nginx at it"
if [ -f "$SITES/default" ] && [ ! -f "$SITES/default.canary-orig" ]; then
	cp -p "$SITES/default" "$SITES/default.canary-orig"
fi
install -m 0644 "$DIR/nginx-canary.conf" "$SITES/canary"
ln -sfn "$SITES/canary" "$ENABLED/canary"
rm -f "$ENABLED/default"
if nginx -t 2>/dev/null; then
	systemctl reload nginx
else
	echo "nginx -t failed with the new site; restoring the stock default" >&2
	rm -f "$ENABLED/canary"
	[ -f "$SITES/default.canary-orig" ] && ln -sfn "$SITES/default.canary-orig" "$ENABLED/default"
	nginx -t
	exit 1
fi

sleep 2
echo "canary-web: $(systemctl is-active canary-web.service)"
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1/api/status || true)"
echo "http://127.0.0.1/api/status: $code"
