"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The instrument's system ID (issue #36): one line in /etc/canary/system-id,
`canary-` plus the 12 hex digits of the WiFi dongle's MAC address (for example
`canary-98038e9f22e5`), created once by system/canary-identity. The acquisition
loop copies it into every frame's metadata, so each image can be traced to the
instrument that made it. The ID is checked before use: it ends up
in a `key=value;key=value` trailer, so it may not contain `;`, `=` or
whitespace.
"""
import re
from pathlib import Path

SYSTEM_ID_FILE = "/etc/canary/system-id"
_VALID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def read_system_id(path=SYSTEM_ID_FILE):
    """Returns (system_id, None), or (None, reason) when the file is missing, empty
    or holds something that is not a valid ID. Only the first line is used."""
    try:
        text = Path(path).read_text()
    except OSError as exc:
        return None, "{} cannot be read ({})".format(path, exc.strerror or exc)
    lines = text.splitlines()
    first = lines[0].strip() if lines else ""
    if not first:
        return None, "{} is empty".format(path)
    if not _VALID.match(first):
        return None, "{} does not hold a valid ID (1-64 letters, digits, '.', '_' or '-')".format(path)
    return first, None
