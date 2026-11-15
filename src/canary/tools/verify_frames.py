#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Checks CANARY frame files for damage, using only the Python standard library, so it runs
on any laptop. Each frame carries its own SHA-256 in the TIFF ImageDescription tag:

    seq=..;unix_ts=..;rate_hz=..;pixel_um=..;pressure_dbar=..;temperature_c=..;sensor_age_s=..;[station_id=..;note=..;]system_id=..;orientation=rot180;sha256=<hex>

The hash covers the pixel bytes followed by the text before ";sha256=", so damage to the
image, the time, the pressure, the temperature or the system ID is all detected.

    verify_frames.py RUN_DIR_OR_ZIP_OR_FILE ...    # prints problems and a summary (folders are searched recursively)
    verify_frames.py -v RUN_DIR                    # also one line per frame with its metadata

Also reports gaps in the sequence numbers (frames the instrument did not write).
Exit status: 0 every frame verified or has no hash (reported), 1 any frame is damaged or unreadable.
"""
import argparse
import hashlib
import struct
import sys
import time
import zipfile
from pathlib import Path

HASH_FIELD = b";sha256="


class FrameError(Exception):
    pass


def parse_frame(data):
    """(pixel bytes, description bytes without the terminating NUL) of a CANARY TIFF."""
    if len(data) < 8 or data[:4] != b"II*\x00":
        raise FrameError("not a CANARY TIFF")
    try:
        ifd = struct.unpack_from("<I", data, 4)[0]
        tags = {}
        for i in range(struct.unpack_from("<H", data, ifd)[0]):
            tag, _typ, count, value = struct.unpack_from("<HHII", data, ifd + 2 + 12 * i)
            tags[tag] = (count, value)
        if tags[259][1] & 0xFFFF != 1:
            raise FrameError("compressed TIFF")
        pixels = data[tags[273][1]:tags[273][1] + tags[279][1]]
        if len(pixels) != tags[279][1]:
            raise FrameError("pixel data truncated")
        count, offset = tags[270]
        description = data[offset:offset + count]
        if len(description) != count or not description.endswith(b"\x00"):
            raise FrameError("description truncated")
    except (struct.error, KeyError):
        raise FrameError("damaged TIFF structure")
    return pixels, description[:-1]


def fields(description):
    out = {}
    for part in description.decode("ascii", "replace").split(";"):
        key, _, value = part.partition("=")
        out[key] = value
    return out


def check_frame(data):
    """('OK' | 'FAIL' | 'NOHASH', description text). Raises FrameError if unreadable."""
    pixels, description = parse_frame(data)
    at = description.rfind(HASH_FIELD)
    if at < 0:
        return "NOHASH", description.decode("ascii", "replace")
    stored = description[at + len(HASH_FIELD):].decode("ascii", "replace")
    digest = hashlib.sha256(pixels)
    digest.update(description[:at])
    return ("OK" if digest.hexdigest() == stored else "FAIL"), description.decode("ascii", "replace")


def summary_line(description):
    f = fields(description.encode("ascii", "replace"))
    try:
        ts = float(f["unix_ts"])
        when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts)) + ".%03dZ" % int((ts % 1) * 1000)
    except (KeyError, ValueError):
        when = "time NA"
    return "{}  {} dbar  {} C  {}".format(when, f.get("pressure_dbar", "NA"),
                                          f.get("temperature_c", "NA"), f.get("system_id", "NA"))


def sources(paths):
    """Yield (group, name, reader) for every frame in the given files, folders and zips."""
    for arg in paths:
        p = Path(arg)
        if p.is_dir():
            for f in sorted(p.rglob("frame_*.tiff")):
                yield str(f.parent), f.name, f.read_bytes
        elif p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for info in sorted(z.infolist(), key=lambda i: i.filename):
                    if info.filename.endswith(".tiff"):
                        yield "{}:{}".format(p, info.filename.rsplit("/", 1)[0] if "/" in info.filename else ""), \
                            info.filename, (lambda n=info.filename: z.read(n))
        else:
            yield str(p.parent), p.name, p.read_bytes


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verify the SHA-256 inside CANARY frame files.")
    ap.add_argument("paths", nargs="+", help="run folders, .zip downloads or single .tiff files")
    ap.add_argument("-v", "--verbose", action="store_true", help="one line per frame, with its metadata")
    args = ap.parse_args(argv)

    counts = {"OK": 0, "FAIL": 0, "NOHASH": 0, "ERROR": 0}
    seqs = {}
    n = 0
    live = sys.stderr.isatty()
    for group, name, read in sources(args.paths):
        n += 1
        try:
            status, desc = check_frame(read())
            info = summary_line(desc)
            seq = fields(desc.encode("ascii", "replace")).get("seq")
            if seq is not None and seq.isdigit():
                seqs.setdefault(group, []).append(int(seq))
        except (FrameError, OSError, zipfile.BadZipFile, KeyError, RuntimeError) as e:
            status, info = "ERROR", str(e)
        counts[status] += 1
        if args.verbose or status != "OK":
            print("{:7s} {}  {}".format(status, name, info))
        if live and n % 25 == 0:
            sys.stderr.write("\r  checked {} frames".format(n))
            sys.stderr.flush()
    if live and n:
        sys.stderr.write("\r" + " " * 30 + "\r")

    gaps = 0
    for group, found in sorted(seqs.items()):
        found = sorted(set(found))
        missing = sorted(set(range(found[0], found[-1] + 1)) - set(found))
        if missing:
            gaps += len(missing)
            shown = ", ".join(map(str, missing[:10])) + (" ..." if len(missing) > 10 else "")
            print("GAP     {}: {} missing sequence number(s): {}".format(group, len(missing), shown))
    print("{} frames: {} verified, {} damaged, {} without a hash, {} unreadable, {} missing from the sequence".format(
        n, counts["OK"], counts["FAIL"], counts["NOHASH"], counts["ERROR"], gaps))
    if n == 0:
        print("no frames found")
    return 1 if counts["FAIL"] or counts["ERROR"] else 0


if __name__ == "__main__":
    sys.exit(main())
