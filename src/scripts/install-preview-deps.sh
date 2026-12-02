#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Installs numpy and scipy for the web interface's reconstruction preview (issue #40) on the board, which has no
# internet and no numpy in its image. The wheels for the board (aarch64, Python 3.13) are downloaded here with pip,
# unpacked, and copied to ~/canary-pylib on the board, where canary/web/preview.py (through reconstruct.py) looks for them. No pip, venv or
# root is needed on the board. About 125 MB of disk; the web service need not be restarted.
#
#   src/scripts/install-preview-deps.sh                   # download, then install on canary@192.168.4.1
#   CANARY_BOARD=canary@192.168.7.2 src/scripts/install-preview-deps.sh
#   WHEEL_DIR=/path/with/wheels src/scripts/install-preview-deps.sh    # use wheels already downloaded (no internet)

set -euo pipefail

BOARD="${CANARY_BOARD:-canary@192.168.4.1}"
NUMPY="${NUMPY_VERSION:-2.5.3}"     # the versions the preview was tested with
SCIPY="${SCIPY_VERSION:-1.18.1}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

WHEELS="${WHEEL_DIR:-}"
if [ -z "$WHEELS" ]; then
	WHEELS="$WORK/wheels"
	echo "- downloading numpy $NUMPY and scipy $SCIPY wheels for the board (aarch64, Python 3.13)"
	python3 -m pip download --only-binary=:all: --no-deps --implementation cp --python-version 3.13 --abi cp313 \
		--platform manylinux_2_28_aarch64 --platform manylinux_2_27_aarch64 --dest "$WHEELS" "numpy==$NUMPY" "scipy==$SCIPY"
fi

echo "- unpacking"
mkdir -p "$WORK/lib"
for w in "$WHEELS"/numpy-*.whl "$WHEELS"/scipy-*.whl; do
	[ -e "$w" ] || { echo "no numpy or scipy wheel in $WHEELS" >&2; exit 1; }
	python3 -m zipfile -e "$w" "$WORK/lib/"
done

echo "- copying to $BOARD:canary-pylib"
rsync -az --delete --info=progress2 "$WORK/lib/" "$BOARD:canary-pylib/"

echo "- checking the import on the board"
ssh "$BOARD" 'python3 -c "import sys, os; sys.path.append(os.path.expanduser(\"~/canary-pylib\")); import numpy, scipy.fft; print(\"numpy\", numpy.__version__, \"scipy\", scipy.__version__)"'
echo "done: the Preview page can now reconstruct"
