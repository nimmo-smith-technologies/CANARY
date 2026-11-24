#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Removes the stock-image packages the instrument does not use (issue #38), listed in packages-purge.txt. Needs no network. The
# removal is simulated first, and the script stops if apt would remove anything that is not in the list (so a dependency
# nobody expected cannot take part of the instrument with it). Packages that are not installed are skipped. Idempotent.
# Run on the board, as root:
#     sudo ./purge-packages.sh
#     DRY_RUN=1 ./purge-packages.sh        # simulates only

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIST="${PACKAGES_LIST:-$DIR/packages-purge.txt}"
DRY_RUN="${DRY_RUN:-0}"

want=() allowed=()
while read -r name; do
	case "$name" in
	'' | '#'*) continue ;;
	+*) allowed+=("${name#+}") ;;
	*) want+=("$name"); allowed+=("$name") ;;
	esac
done < "$LIST"

installed=()
for p in "${want[@]}"; do
	if dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q '^install ok installed'; then installed+=("$p"); fi
done
if [ "${#installed[@]}" = 0 ]; then
	echo "purge-packages: none of the listed packages is installed, nothing to do"
	exit 0
fi

echo "  - simulating the removal of ${#installed[@]} packages"
sim="$(apt-get -s purge "${installed[@]}")"
removed="$(printf '%s\n' "$sim" | sed -n 's/^Purg \([^ ]*\).*/\1/p')"
bad=""
for p in $removed; do
	ok=0
	for a in "${allowed[@]}"; do [ "$a" = "$p" ] && ok=1; done
	[ "$ok" = 1 ] || bad="$bad $p"
done
if [ -n "$bad" ]; then
	echo "purge-packages: the removal would also take out packages that are not in the list:$bad" >&2
	echo "nothing was removed; check what depends on the listed packages" >&2
	exit 1
fi
before="$(df -k --output=used / | tail -1)"
echo "    $(printf '%s\n' "$removed" | wc -l) packages, all in the list"
if [ "$DRY_RUN" = 1 ]; then
	echo "purge-packages: dry run, nothing removed"
	exit 0
fi
echo "  - removing"
DEBIAN_FRONTEND=noninteractive apt-get -y purge "${installed[@]}" > /dev/null
after="$(df -k --output=used / | tail -1)"
echo "purge-packages: done, the root filesystem went from $((before / 1024)) MB to $((after / 1024)) MB used"
