#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Install a compiled device-tree overlay (.dtbo) onto the board: copies it to
/boot/firmware/overlays/ and adds it to the CANARY extlinux.conf boot
entries. Idempotent, and reusable for any CANARY overlay.

Run on the board itself, as root:
    sudo ./install.py <overlay.dtbo>                    # every "canary*" entry
    sudo ./install.py <overlay.dtbo> --label canary-wifi  # that entry only
    sudo ./install.py <overlay.dtbo> --label canary-wifi --set-default

Without --label the overlay is added to the "canary" entry and to every other
entry named "canary-...", so entries created with --label keep receiving the
base overlays. If no "canary" entry exists yet it is created from the
template and set as the boot default, so that unattended boots, with nobody
at the console, use it.

With --label NAME (NAME is "canary-..."), the overlay is added to that entry
only. If the entry doesn't exist it is created as a copy of the "canary"
entry (which must exist). The boot default is left alone unless --set-default
is given, which makes that entry the default.

A reboot is required to apply any newly-added overlay. Recovery path if
anything goes wrong: pull the microSD, mount it elsewhere, restore
extlinux.conf.bak or edit the default line back (the serial console,
docs/troubleshooting.md, also shows how far a boot got).
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

OVERLAYS_DIR = Path("/boot/firmware/overlays")
EXTLINUX_CONF = Path("/boot/firmware/extlinux/extlinux.conf")
BASE_LABEL = "canary"
LABEL_RE = re.compile(r"^canary(-[A-Za-z0-9_-]+)?$")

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


def parse(conf_text):
    """Split extlinux.conf into header lines and a list of [name, lines] label blocks."""
    header, blocks = [], []
    for line in conf_text.splitlines():
        if line.startswith("label "):
            blocks.append([line[len("label "):].strip(), [line]])
        elif blocks:
            blocks[-1][1].append(line)
        else:
            header.append(line)
    return header, blocks


def render(header, blocks):
    lines = list(header)
    for _, block_lines in blocks:
        lines.extend(block_lines)
    return "\n".join(lines) + "\n"


def add_overlay(block_lines, overlay_path):
    """Add overlay_path to a block's fdtoverlays line. Returns True if it changed."""
    for i, line in enumerate(block_lines):
        if line.strip().startswith("fdtoverlays "):
            existing = line.split()[1:]
            if overlay_path in existing:
                return False
            indent = line[: len(line) - len(line.lstrip())]
            block_lines[i] = indent + "fdtoverlays " + " ".join(existing + [overlay_path])
            return True
    for i, line in enumerate(block_lines):
        if line.strip().startswith("fdtdir "):
            block_lines.insert(i + 1, f"    fdtoverlays {overlay_path}")
            return True
    block_lines.append(f"    fdtoverlays {overlay_path}")
    return True


def set_default(conf_text, label):
    """Make label the boot default. Returns (new_text, changed)."""
    m = re.search(r"^default (.*)$", conf_text, re.MULTILINE)
    if m is None:
        die("no 'default' line found in extlinux.conf — refusing to guess, edit manually")
    if m.group(1).strip() == label:
        return conf_text, False
    return conf_text[: m.start()] + f"default {label}" + conf_text[m.end():], True


def apply(conf_text, overlay_path, label=None, make_default=False):
    """Returns (new_conf_text, list_of_changes). An empty list means nothing to do."""
    header, blocks = parse(conf_text)
    by_name = {name: lines for name, lines in blocks}
    changes = []

    if label is None:
        targets = [n for n in by_name if LABEL_RE.match(n)]
        if not targets:
            new_label = TEMPLATE_LABEL.format(name=BASE_LABEL, overlay=overlay_path)
            new_conf = conf_text.rstrip("\n") + "\n" + new_label
            new_conf, n = re.subn(r"^default .*$", f"default {BASE_LABEL}", new_conf, count=1, flags=re.MULTILINE)
            if n == 0:
                die("no 'default' line found in extlinux.conf — refusing to guess, edit manually")
            return new_conf, [f"created '{BASE_LABEL}' label with {overlay_path} and set it as default"]
        for name in targets:
            if add_overlay(by_name[name], overlay_path):
                changes.append(f"added {overlay_path} to the '{name}' label")
        return render(header, blocks), changes

    if not LABEL_RE.match(label):
        die(f"label must be 'canary' or 'canary-...', not '{label}'")
    if label not in by_name:
        if BASE_LABEL not in by_name:
            die(f"no '{BASE_LABEL}' label to copy — install a base overlay first")
        clone = [f"label {label}"] + list(by_name[BASE_LABEL][1:])
        blocks.append([label, clone])
        by_name[label] = clone
        changes.append(f"created '{label}' label as a copy of '{BASE_LABEL}'")
    if add_overlay(by_name[label], overlay_path):
        changes.append(f"added {overlay_path} to the '{label}' label")
    new_conf = render(header, blocks)
    if make_default:
        new_conf, changed = set_default(new_conf, label)
        if changed:
            changes.append(f"set '{label}' as the boot default")
    return new_conf, changes


def main():
    ap = argparse.ArgumentParser(description="Install a device-tree overlay into the CANARY boot entries.")
    ap.add_argument("overlay", help="compiled overlay (.dtbo)")
    ap.add_argument("--label", help="add to this 'canary-...' entry only (created from 'canary' if missing)")
    ap.add_argument("--set-default", action="store_true", help="make the --label entry the boot default")
    args = ap.parse_args()

    src = Path(args.overlay)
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
    if args.set_default and not args.label:
        die("--set-default needs --label")
    new_conf, changes = apply(conf, overlay_path, args.label, args.set_default)

    if not changes:
        where = f"the '{args.label}' label" if args.label else "every 'canary' label"
        print(f"{overlay_path} already in {where} — nothing to do.")
        return

    backup = EXTLINUX_CONF.with_suffix(".conf.bak")
    shutil.copy2(EXTLINUX_CONF, backup)
    EXTLINUX_CONF.write_text(new_conf)
    for change in changes:
        print(change[0].upper() + change[1:] + ".")
    print(f"Backup of the previous extlinux.conf saved at {backup}.")
    print("Reboot to apply.")


if __name__ == "__main__":
    main()
