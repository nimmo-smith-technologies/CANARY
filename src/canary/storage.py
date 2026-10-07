"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Storage arithmetic shared by the acquisition loop's free-space guard and the web
interface's capacity display, so the two cannot disagree. A frame is an uncompressed
8-bit TIFF of the full sensor (about 1.02 MB), so at 5 Hz the card fills at about
5 MB/s. The guard keeps a reserve free for the rest of the system (logs, the journal,
deploys); the instrument stops writing frames when the free space reaches it.
"""
from hardware import HEIGHT, WIDTH

DEFAULT_RESERVE_BYTES = 1024 ** 3  # kept free for the system: about 3 minutes of frames at 5 Hz
FRAME_BYTES_ESTIMATE = WIDTH * HEIGHT + 512  # the pixels, plus the TIFF header and metadata (about 380 bytes, including the SHA-256, measured)
SUPPORTED_RATES_HZ = (5.0, 1.0, 0.5, 0.1)  # the sampling rates planned in issue #31
DEFAULT_RATE_HZ = 5.0


def usable_bytes(free_bytes, reserve_bytes):
    """Space frames may still use: the free space above the reserve."""
    return max(0, int(free_bytes) - int(reserve_bytes))


def frames_that_fit(free_bytes, reserve_bytes, frame_bytes=FRAME_BYTES_ESTIMATE):
    return usable_bytes(free_bytes, reserve_bytes) // int(frame_bytes)


def seconds_at_rate(frames, rate_hz):
    """How long `frames` last at `rate_hz`; 0 for no frames or a non-positive rate."""
    return frames / rate_hz if frames > 0 and rate_hz > 0 else 0.0


def capacity(free_bytes, reserve_bytes, frame_bytes=FRAME_BYTES_ESTIMATE, rate_hz=DEFAULT_RATE_HZ,
             rates=SUPPORTED_RATES_HZ):
    """What the free space can hold: images, and run time at `rate_hz` and at each of `rates`."""
    frames = frames_that_fit(free_bytes, reserve_bytes, frame_bytes)
    return {
        "free_bytes": int(free_bytes), "reserve_bytes": int(reserve_bytes),
        "usable_bytes": usable_bytes(free_bytes, reserve_bytes), "frame_bytes": int(frame_bytes),
        "frames": frames, "rate_hz": rate_hz, "seconds": seconds_at_rate(frames, rate_hz),
        "rates": [{"hz": hz, "seconds": seconds_at_rate(frames, hz)} for hz in rates],
    }
