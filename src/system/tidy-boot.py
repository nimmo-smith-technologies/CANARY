#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Tidies the boot menu (issue #38): keeps the two CANARY entries, "canary-wifi" (the default: USB0 in host mode for the WiFi dongle)
and "canary" (the USB tether), and removes the stock entries ("microSD (failsafe)", "copy microSD to eMMC", the TechLab ones and so on).
The "canary-wifi" entry also gets "canary.usb=host" on its kernel command line; the USB gadget services (bb-usb-gadgets,
the gadget serial login) do not start when it is there, since USB0 is a host in that entry and they cannot work (they looped
every 40 s, took 7 s at boot and filled the journal). The tether entry is unchanged. Idempotent. Both entries must exist
already (system/install.sh needs wifi/ and pru/overlays/install.py to have run first); otherwise nothing is changed.

Run on the board, as root:
    sudo ./tidy-boot.py [PATH-TO-extlinux.conf]     # default /boot/firmware/extlinux/extlinux.conf; a backup is saved beside it
"""
import re
import shutil
import sys
from pathlib import Path

CONF = Path("/boot/firmware/extlinux/extlinux.conf")
KEEP = ("canary-wifi", "canary")
MARK = "canary.usb=host"


class TidyError(Exception):
    pass


def tidy(text):
    """Returns the tidied text. Raises TidyError (changing nothing) if either CANARY entry is missing."""
    header, blocks = [], []
    for line in text.splitlines():
        if line.startswith("label "):
            blocks.append([line[len("label "):].strip(), [line]])
        elif blocks:
            blocks[-1][1].append(line)
        else:
            header.append(line)
    names = [n for n, _ in blocks]
    for k in KEEP:
        if k not in names:
            raise TidyError("no '%s' entry in the boot menu; run provision.sh (or wifi/install.sh) first" % k)
    out = list(header)
    for name, lines in blocks:
        if name not in KEEP:
            continue
        if name == "canary-wifi":
            lines = [
                (l if MARK in l else l.rstrip() + " " + MARK) if l.strip().startswith("append ") else l
                for l in lines
            ]
        # blank lines inside a block are kept as they are, one separates entries
        out.extend(lines)
    out_text = "\n".join(out).rstrip("\n") + "\n"
    if re.search(r"^default .*$", out_text, re.MULTILINE):
        out_text = re.sub(r"^default .*$", "default canary-wifi", out_text, count=1, flags=re.MULTILINE)
    else:
        raise TidyError("no 'default' line in the boot menu")
    return out_text


def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else CONF
    text = path.read_text()
    try:
        new = tidy(text)
    except TidyError as e:
        print("tidy-boot: " + str(e), file=sys.stderr)
        return 1
    if new == text:
        print("tidy-boot: the boot menu is already tidy")
        return 0
    backup = path.with_name(path.name + ".pre-tidy")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_text(new)
    labels = [m.group(1).strip() for m in re.finditer(r"^label (.*)$", new, re.MULTILINE)]
    print("tidy-boot: entries now %s; default canary-wifi; the previous file is %s" % (", ".join(labels), backup))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
