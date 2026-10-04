#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Install a compiled PRU pinmux overlay (.dtbo) onto the board: copies it to
/boot/firmware/overlays/ and adds it to the "canary" extlinux.conf label
(creating that label from "microSD (default)" if it doesn't exist yet, and
setting it as the boot default). Idempotent, and reusable for future
overlays beyond the laser trigger one.

Run on the board itself, as root:
    sudo ./install.py <overlay.dtbo>

A reboot is required to actually apply any newly-added overlay. The label
is set as the default (rather than added alongside) so that unattended
boots, with nobody at the console, use it. Recovery path if anything goes
wrong: pull the microSD, mount it elsewhere, restore extlinux.conf.bak or
edit the default line back (the serial console, docs/troubleshooting.md,
also shows how far a boot got).
"""
import re
import shutil
import sys
from pathlib import Path

OVERLAYS_DIR = Path("/boot/firmware/overlays")
EXTLINUX_CONF = Path("/boot/firmware/extlinux/extlinux.conf")
LABEL_NAME = "canary"

TEMPLATE_LABEL = """label {name}
    kernel /Image.gz
    append console=ttyS2,115200n8 earlycon=ns16550a,mmio32,0x02860000 root=/dev/mmcblk1p3 ro rootfstype=ext4 fsck.repair=yes resume=/dev/mmcblk1p2 rootwait net.ifnames=0
    fdtdir /
    fdtoverlays {overlay}
    #initrd /initrd.img
"""


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def apply(conf_text, overlay_path):
    """Returns (new_conf_text, description_of_change_or_None_if_noop)."""
    label_match = re.search(
        rf"^label {re.escape(LABEL_NAME)}\n(?:.*\n)*?(?=\nlabel |\Z)",
        conf_text,
        re.MULTILINE,
    )

    if label_match:
        block = label_match.group(0)
        fdt_match = re.search(r"^(\s*)fdtoverlays (.*)$", block, re.MULTILINE)
        if fdt_match:
            existing = fdt_match.group(2).split()
            if overlay_path in existing:
                return conf_text, None
            new_line = fdt_match.group(1) + "fdtoverlays " + " ".join(existing + [overlay_path])
            new_block = block[: fdt_match.start()] + new_line + block[fdt_match.end() :]
        else:
            new_block = block.rstrip("\n") + f"\n    fdtoverlays {overlay_path}\n"
        new_conf = conf_text[: label_match.start()] + new_block + conf_text[label_match.end() :]
        return new_conf, f"added {overlay_path} to the existing '{LABEL_NAME}' label"

    new_label = TEMPLATE_LABEL.format(name=LABEL_NAME, overlay=overlay_path)
    new_conf = conf_text.rstrip("\n") + "\n\n" + new_label
    new_conf, n = re.subn(r"^default .*$", f"default {LABEL_NAME}", new_conf, count=1, flags=re.MULTILINE)
    if n == 0:
        die("no 'default' line found in extlinux.conf — refusing to guess, edit manually")
    return new_conf, f"created '{LABEL_NAME}' label with {overlay_path} and set it as default"


def main():
    if len(sys.argv) != 2:
        die("usage: install.py <overlay.dtbo>")
    src = Path(sys.argv[1])
    if not src.is_file():
        die(f"{src} not found")
    if src.suffix != ".dtbo":
        die(f"{src} doesn't look like a compiled overlay (.dtbo)")

    OVERLAYS_DIR.mkdir(parents=True, exist_ok=True)
    dest = OVERLAYS_DIR / src.name
    shutil.copy2(src, dest)
    print(f"Copied {src.name} to {dest}")

    overlay_path = f"/overlays/{src.name}"
    conf = EXTLINUX_CONF.read_text()
    new_conf, change = apply(conf, overlay_path)

    if change is None:
        print(f"{overlay_path} already in the '{LABEL_NAME}' label — nothing to do.")
        return

    backup = EXTLINUX_CONF.with_suffix(".conf.bak")
    shutil.copy2(EXTLINUX_CONF, backup)
    EXTLINUX_CONF.write_text(new_conf)
    print(f"{change.capitalize()}.")
    print(f"Backup of the previous extlinux.conf saved at {backup}.")
    print("Reboot to apply.")


if __name__ == "__main__":
    main()
