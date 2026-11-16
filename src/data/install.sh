#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# One-time setup of the data store and its read-only SFTP account (issue #27):
#   /srv/canary          owned by root: the SFTP account is confined to it (sshd requires this)
#   /srv/canary/data     owned by canary: where the acquisition loop writes each run
#   canary-data          an account with no shell, read-only, that sees only /srv/canary
# Data already in ~canary/canary-data is moved into the new store, and the demo runs in demo/ are copied in once. The account's password is
# CANARY_DATA_PASSWORD if set, else the default below; it is set only when the account is
# created, so re-running does not change a password that has been changed. Idempotent. Run on
# the board itself, as root:
#     sudo ./install.sh
#     sudo CANARY_DATA_PASSWORD='something else' ./install.sh    # when first creating the account
#     sudo CANARY_DEMO_REINSTALL=1 ./install.sh                  # put back any demo run that has been deleted

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER_NAME=canary-data
ROOT=/srv/canary
DATA=$ROOT/data
DEFAULT_PASSWORD='ocean-intelligence-for-everyone'  # the same as the WiFi default: the data is not confidential

echo "  - creating $DATA"
install -d -m 0755 -o root -g root /srv "$ROOT"
install -d -m 0755 -o canary -g canary "$DATA"

old=/home/canary/canary-data
if [ -d "$old" ] && [ -n "$(ls -A "$old" 2>/dev/null)" ]; then
	echo "  - moving the existing data from $old into $DATA"
	for d in "$old"/*; do
		mv -n "$d" "$DATA"/
	done
fi

# the demo runs (demo/): copied the first time this installer runs, so a fresh board has holograms to look at on the Preview page; a run
# that is deleted later is not put back (the marker), and a run of the same name that is already there is left alone.
# CANARY_DEMO_REINSTALL=1 ignores the marker and puts back any demo run that is missing.
marker=/var/lib/canary/demo-data-installed
if [ ! -e "$marker" ] || [ -n "${CANARY_DEMO_REINSTALL:-}" ]; then
	echo "  - copying the demo runs into $DATA"
	for d in "$DIR"/demo/*/; do
		[ -d "$d" ] || continue
		name="$(basename "$d")"
		if [ -e "$DATA/$name" ]; then
			continue
		fi
		install -d -m 0755 -o canary -g canary "$DATA/$name"
		for f in "$d"*; do
			install -m 0644 -o canary -g canary "$f" "$DATA/$name/"
		done
	done
	install -d -m 0755 -o canary -g canary /var/lib/canary
	touch "$marker"
else
	echo "  - the demo runs were installed before: not copied again"
fi

if id "$USER_NAME" >/dev/null 2>&1; then
	echo "  - account $USER_NAME exists: its password is left as it is"
else
	echo "  - creating the read-only account $USER_NAME (no shell, confined to $ROOT)"
	useradd --system --home-dir "$ROOT" --no-create-home --shell /usr/sbin/nologin "$USER_NAME"
	echo "$USER_NAME:${CANARY_DATA_PASSWORD:-$DEFAULT_PASSWORD}" | chpasswd
	if [ -z "${CANARY_DATA_PASSWORD:-}" ]; then
		echo "    its password is the default (see data/install.sh)"
	fi
fi

echo "  - confining the account in sshd"
conf=/etc/ssh/sshd_config.d/50-canary-data.conf
install -m 0644 "$DIR/50-canary-data.conf" "$conf"
if sshd -t; then
	systemctl reload ssh
else
	echo "sshd rejected the new configuration; removing it" >&2
	rm -f "$conf"
	sshd -t
	exit 1
fi

# the web interface lists and serves the store: make it look again if it was started before the store existed
systemctl try-restart canary-web.service 2>/dev/null || true

echo "data store: $(ls -ld "$DATA" | awk '{print $1, $3}')  account: $(id -un "$USER_NAME")"
echo "try: sftp $USER_NAME@$(hostname)    (it starts in /data and cannot write)"
