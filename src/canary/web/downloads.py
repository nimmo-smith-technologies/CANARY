"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Downloading acquisition data over HTTP (issue #27). A run is sent as a zip that is built
and compressed while it is being sent (Deflate level 1): nothing is compressed on the
card, and no temporary file is made. On the board that costs about 120 ms per 1 MB frame
on one core, faster than the WiFi link, and saves roughly 15-30% of the bytes sent on
holograms (they are noisy, so lossless compression gains little). Single files are
sent as they are, with Range support so a download can resume.
"""
import io
import shutil
import time
import zipfile

CHUNK = 256 * 1024
ZIP_LEVEL = 1


class _Stream(io.RawIOBase):
    """Presents a write function as an unseekable file, which zipfile writes to with data descriptors."""

    def __init__(self, write):
        self._write = write

    def writable(self):
        return True

    def write(self, data):
        self._write(bytes(data))
        return len(data)


def stream_zip(write, run, paths, level=ZIP_LEVEL, chunk=CHUNK):
    """Write a zip of `paths` (stored as `<run>/<name>`) through `write(bytes)`, compressing as it goes."""
    zf = zipfile.ZipFile(_Stream(write), "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True,
                         compresslevel=level)
    for path in paths:
        info = zipfile.ZipInfo("{}/{}".format(run, path.name), date_time=time.gmtime(max(path.stat().st_mtime, 315532800))[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        with open(path, "rb") as src, zf.open(info, "w") as dest:
            shutil.copyfileobj(src, dest, chunk)
    zf.close()


def parse_range(header, size):
    """The byte range asked for as (start, end) inclusive, None if there is no usable Range header
    (send the whole file), or "invalid" if the range cannot be satisfied (416). Only a single range is
    supported; anything else is treated as no range."""
    if not header or not header.startswith("bytes=") or "," in header:
        return None
    spec = header[len("bytes="):].strip()
    first, sep, last = spec.partition("-")
    if not sep:
        return None
    try:
        if first == "":                      # the last N bytes
            n = int(last)
            if n <= 0:
                return "invalid"
            return (max(0, size - n), size - 1) if size else "invalid"
        start = int(first)
        end = int(last) if last != "" else size - 1
    except ValueError:
        return None
    if start >= size or start < 0 or end < start:
        return "invalid"
    return (start, min(end, size - 1))


def send_range(write, path, start, end, chunk=CHUNK):
    """Write bytes start..end (inclusive) of a file through `write`."""
    left = end - start + 1
    with open(path, "rb") as f:
        f.seek(start)
        while left > 0:
            data = f.read(min(chunk, left))
            if not data:
                break
            write(data)
            left -= len(data)
