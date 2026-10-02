#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Minimal acquisition loop (issue #15): the end-to-end pipeline from
triggered camera capture to frames safely on the microSD card, ahead of
any web interface or reconstruction integration.

Loads the PRU0 camera trigger firmware (camera-only -- laser integration
is a separate step, see offset_trigger/ and the laser-safety note in
issue #11), then captures frames over USB1 and writes each one as an
individual uncompressed 8-bit grayscale TIFF with a metadata trailer in
the ImageDescription tag (timestamp, sequence number; pressure/
temperature placeholders until those sensors exist). Individual files
by design, not a single stream: each frame is a complete, independent
file as soon as it's written, so a power loss mid-run only risks the
one frame being captured, not the whole run (see issues #10/#15).

5Hz is CANARY's decided default rate for this acquisition path (see
issues #10/#15) -- that's what the loaded firmware produces, this script
doesn't set the rate itself. A different system/microSD card may need a
different rate: re-run tools/calibrate_max_framerate.py on it and swap
in the matching firmware before relying on this.

Run on the board:
    python3 acquisition.py                      # run until Ctrl-C
    python3 acquisition.py --count 100           # stop after 100 frames
    python3 acquisition.py --output-dir ~/data   # override where frames land
"""
import argparse
import os
import signal
import struct
import subprocess
import sys
import time
from pathlib import Path

WIDTH = 1280
HEIGHT = 800
RAW_FRAME_BYTES = WIDTH * HEIGHT * 2  # YUYV from v4l2-ctl
PIXEL_BYTES = WIDTH * HEIGHT  # Y-plane only (OV9281 is monochrome)

# Practically-unbounded request to v4l2-ctl when no --count is given;
# the real stop condition is the signal handler below, not this number.
UNBOUNDED_STREAM_COUNT = 2**31 - 1

_stop_requested = False


def _handle_stop_signal(signum, frame):
    global _stop_requested
    _stop_requested = True


def default_firmware_path():
    here = Path(__file__).resolve()
    return here.parents[1] / "pru" / "camera_trigger" / "camera_trigger.out"


def default_load_sh_path():
    here = Path(__file__).resolve()
    return here.parents[1] / "pru" / "load.sh"


def load_trigger_firmware(fw_path, remoteproc="remoteproc1"):
    subprocess.run(["bash", str(default_load_sh_path()), str(fw_path), remoteproc], check=True)
    time.sleep(1)


def ensure_device_free(device, retries=5):
    for _ in range(retries):
        result = subprocess.run(["fuser", device], capture_output=True)
        if result.returncode != 0:
            return True
        subprocess.run(["pkill", "-9", "-f", f"v4l2-ctl -d {device}"])
        time.sleep(2)
    return False


def setup_camera(device):
    for cmd in (
        ["v4l2-ctl", "-d", device, "--set-fmt-video", f"width={WIDTH},height={HEIGHT},pixelformat=YUYV"],
        ["v4l2-ctl", "-d", device, "-c", "auto_exposure=1"],
        ["v4l2-ctl", "-d", device, "-c", "exposure_time_absolute=100"],
        ["v4l2-ctl", "-d", device, "-c", "exposure_dynamic_framerate=1"],
    ):
        subprocess.run(cmd, check=True, capture_output=True)


def write_tiff_gray8(path, pixel_bytes, description):
    """Minimal uncompressed 8-bit grayscale TIFF, metadata trailer in
    ImageDescription -- same format validated in the issue #10/#15 testing."""
    desc_bytes = description.encode("ascii") + b"\x00"
    pixel_offset = 8
    ifd_offset = pixel_offset + len(pixel_bytes)
    TYPE_ASCII, TYPE_SHORT, TYPE_LONG, TYPE_RATIONAL = 2, 3, 4, 5
    tag_defs = [
        (256, TYPE_LONG, 1, WIDTH), (257, TYPE_LONG, 1, HEIGHT),
        (258, TYPE_SHORT, 1, 8), (259, TYPE_SHORT, 1, 1), (262, TYPE_SHORT, 1, 1),
        (270, TYPE_ASCII, len(desc_bytes), None), (273, TYPE_LONG, 1, pixel_offset),
        (277, TYPE_SHORT, 1, 1), (278, TYPE_LONG, 1, HEIGHT),
        (279, TYPE_LONG, 1, len(pixel_bytes)),
        (282, TYPE_RATIONAL, 1, None), (283, TYPE_RATIONAL, 1, None), (296, TYPE_SHORT, 1, 2),
    ]
    ifd_size = 2 + len(tag_defs) * 12 + 4
    extra_offset = ifd_offset + ifd_size
    offsets, extra, cur = {}, bytearray(), extra_offset
    offsets[270] = cur; extra += desc_bytes; cur += len(desc_bytes)
    if len(desc_bytes) % 2:
        extra += b"\x00"; cur += 1
    offsets[282] = cur; extra += struct.pack("<II", 72, 1); cur += 8
    offsets[283] = cur; extra += struct.pack("<II", 72, 1); cur += 8

    out = bytearray(struct.pack("<2sHI", b"II", 42, ifd_offset))
    out += pixel_bytes
    ifd = bytearray(struct.pack("<H", len(tag_defs)))
    for tag, typ, count, val in tag_defs:
        if typ == TYPE_SHORT:
            value_field = struct.pack("<HH", val, 0)
        elif typ == TYPE_LONG:
            value_field = struct.pack("<I", val)
        else:
            value_field = struct.pack("<I", offsets[tag])
        ifd += struct.pack("<HHI", tag, typ, count) + value_field
    ifd += struct.pack("<I", 0)
    out += ifd + extra
    path.write_bytes(bytes(out))


def run(device, output_dir, count):
    n_frames = count if count is not None else UNBOUNDED_STREAM_COUNT
    fifo_path = Path("/tmp/canary_acquisition.fifo")
    if fifo_path.exists():
        fifo_path.unlink()
    os.mkfifo(fifo_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    v4l2_proc = subprocess.Popen(
        ["v4l2-ctl", "-d", device, "--stream-mmap", f"--stream-count={n_frames}",
         f"--stream-to={fifo_path}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    fifo_fd = os.open(fifo_path, os.O_RDONLY)
    written = 0
    try:
        while not _stop_requested and (count is None or written < count):
            buf = bytearray()
            while len(buf) < RAW_FRAME_BYTES:
                chunk = os.read(fifo_fd, RAW_FRAME_BYTES - len(buf))
                if not chunk:
                    print("Camera stream ended unexpectedly", file=sys.stderr)
                    return written
                buf += chunk
            t_frame = time.time()
            y_plane = bytes(buf[0::2])
            ms = int((t_frame % 1) * 1000)
            fname = "frame_{}_{:03d}ms_{:06d}.tiff".format(
                time.strftime("%Y%m%dT%H%M%S", time.gmtime(t_frame)), ms, written
            )
            desc = "seq={};unix_ts={:.6f};pressure_dbar=NA;temperature_c=NA".format(written, t_frame)
            write_tiff_gray8(output_dir / fname, y_plane, desc)
            written += 1
    finally:
        os.close(fifo_fd)
        v4l2_proc.terminate()
        try:
            v4l2_proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            v4l2_proc.kill()
        fifo_path.unlink(missing_ok=True)

    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--device", default="/dev/video0")
    parser.add_argument("--output-dir", default=None,
                         help="default: ~/canary-data/<run start time>/")
    parser.add_argument("--count", type=int, default=None,
                         help="stop after this many frames (default: run until Ctrl-C/SIGTERM)")
    parser.add_argument("--firmware", default=None,
                         help=f"PRU trigger firmware to load (default: {default_firmware_path()})")
    parser.add_argument("--remoteproc", default="remoteproc1")
    parser.add_argument("--no-load-firmware", action="store_true",
                         help="skip loading PRU firmware (assume it's already running)")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, _handle_stop_signal)
    signal.signal(signal.SIGTERM, _handle_stop_signal)

    output_dir = Path(args.output_dir) if args.output_dir else (
        Path.home() / "canary-data" / time.strftime("%Y%m%dT%H%M%S")
    )

    if not args.no_load_firmware:
        fw_path = Path(args.firmware) if args.firmware else default_firmware_path()
        print(f"Loading {fw_path} onto {args.remoteproc}...")
        load_trigger_firmware(fw_path, args.remoteproc)

    if not ensure_device_free(args.device):
        print(f"FATAL: {args.device} busy, could not clear", file=sys.stderr)
        sys.exit(1)
    setup_camera(args.device)

    print(f"Writing frames to {output_dir}")
    if args.count is None:
        print("Running until interrupted (Ctrl-C)...")
    t0 = time.time()
    written = run(args.device, output_dir, args.count)
    elapsed = time.time() - t0

    print(f"Captured {written} frames in {elapsed:.1f}s to {output_dir}")


if __name__ == "__main__":
    main()
