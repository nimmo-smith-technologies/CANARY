#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Hardware access for the acquisition loop (issue #32): the U1V11F5 boost
enable that powers the camera (P2.06, GPIO line "P2.06"), the enable of the
9 V boost that powers the laser driver (P2.08, line "P2.08"; bench tool only,
the acquisition loop does not switch it), the PRU0 trigger firmware, and the
USB camera stream. None of it needs root: the
`canary` user is in the `gpio` group, which owns the GPIO chips and the PRU
remoteproc files.

A boost's enable line holds the last value written to it after the process
that set it exits (observed on the bench for the camera boost), so a crash or
SIGKILL leaves the boost in whatever state it was in. The acquisition loop
switches the camera boost off on every normal exit path; for any other case
the same module is a command-line tool. `laser-boost on` stays on after the
command returns, until `laser-boost off`:

    python3 hardware.py boost on|off|status
    python3 hardware.py laser-boost on|off|status
    python3 hardware.py pru stop|status
"""
import os
import select
import subprocess
import sys
import time
from pathlib import Path

WIDTH = 1280
PIXEL_UM = 3.0      # the OV9281's pixel pitch, micrometres: written into every frame's metadata (acquisition.py, web/capture.py)
HEIGHT = 800
RAW_FRAME_BYTES = WIDTH * HEIGHT * 2  # YUYV from v4l2-ctl

# Selectable sampling rates (issue #31). The PRU trigger period is a compile-time constant, so there is one firmware per
# trigger rate (src/pru/camera_trigger/Makefile): camera_trigger.out is 5 Hz, the others camera_trigger_<tag>.out. The
# camera delivers no frames once its trigger period passes about 5 s (bench test 2026-10-16: 5 s works; 6, 7, 7.5 and 10 s
# give none), so 0.1 Hz is every fifth frame of the 0.5 Hz trigger. rate -> (trigger firmware tag, keep 1 frame in N).
RATES_HZ = (5.0, 1.0, 0.5, 0.1)
RATE_PLAN = {5.0: (None, 1), 1.0: ("1hz", 1), 0.5: ("0p5hz", 1), 0.1: ("0p5hz", 5)}


def keep_every(rate_hz):
    """How many camera frames go by for each one kept at this sampling rate."""
    return RATE_PLAN[check_rate(rate_hz)][1]


def check_rate(rate_hz):
    """The matching selectable rate, or ValueError."""
    for r in RATES_HZ:
        if abs(rate_hz - r) < 1e-9:
            return r
    raise ValueError("the sampling rate must be one of {} Hz".format(", ".join("{:g}".format(r) for r in RATES_HZ)))


BOOST_LINE_NAME = "P2.06"
LASER_BOOST_LINE_NAME = "P2.08"
BOOST_CHIP = "/dev/gpiochip2"
BOOST_OFF_SETTLE_S = 3.0  # time with the boost off before switching it on again
REMOTEPROC_DIR = Path("/sys/class/remoteproc")


class Boost:
    """Enable line of a boost regulator: by default the 5 V camera boost."""

    def __init__(self, chip=BOOST_CHIP, line_name=BOOST_LINE_NAME):
        self._chip = chip
        self._line_name = line_name
        self._request = None
        self._offset = None

    def _open(self, initial_active):
        import gpiod
        from gpiod.line import Direction, Value

        if self._request is not None:
            return
        with gpiod.Chip(self._chip) as chip:
            self._offset = chip.line_offset_from_id(self._line_name)
        self._request = gpiod.request_lines(
            self._chip,
            consumer="canary",
            config={self._offset: gpiod.LineSettings(
                direction=Direction.OUTPUT,
                output_value=Value.ACTIVE if initial_active else Value.INACTIVE)},
        )

    def _set(self, active):
        from gpiod.line import Value

        self._open(active)
        self._request.set_value(self._offset, Value.ACTIVE if active else Value.INACTIVE)

    def on(self):
        self._set(True)

    def off(self):
        self._set(False)

    def close(self):
        """Release the line (it keeps its last value)."""
        if self._request is not None:
            self._request.release()
            self._request = None


class Pru:
    """PRU0 trigger firmware, loaded and stopped through remoteproc."""

    def __init__(self, remoteproc="remoteproc1", firmware=None):
        self.remoteproc = remoteproc
        self.firmware = firmware
        here = Path(__file__).resolve()
        self._load_sh = here.parents[1] / "pru" / "load.sh"
        self.default_firmware = here.parents[1] / "pru" / "camera_trigger" / "camera_trigger.out"

    def firmware_for_rate(self, rate_hz):
        """Path of the trigger firmware for one of the selectable rates."""
        tag = RATE_PLAN[check_rate(rate_hz)][0]
        return self.default_firmware if tag is None else self.default_firmware.with_name("camera_trigger_{}.out".format(tag))

    def start(self):
        fw = Path(self.firmware) if self.firmware else self.default_firmware
        if not fw.is_file():
            raise FileNotFoundError("PRU firmware {} not found; build it with 'make' in {}".format(fw, fw.parent))
        subprocess.run(["bash", str(self._load_sh), str(fw), self.remoteproc],
                       check=True, capture_output=True)

    def stop(self):
        try:
            (REMOTEPROC_DIR / self.remoteproc / "state").write_text("stop")
        except OSError:
            pass

    def state(self):
        try:
            return (REMOTEPROC_DIR / self.remoteproc / "state").read_text().strip()
        except OSError:
            return "unknown"


class Camera:
    """USB camera streamed through v4l2-ctl into a FIFO, read with timeouts."""

    FIFO = Path("/tmp/canary_acquisition.fifo")

    def __init__(self, device="/dev/video0"):
        self.device = device
        self._proc = None
        self._fd = None
        self._buf = bytearray()

    def present(self):
        return os.path.exists(self.device)

    def wait_gone(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            if not self.present():
                return True
            time.sleep(0.2)
        return False

    def wait_present(self, timeout):
        """Wait for the device node and for the camera to answer a query."""
        end = time.time() + timeout
        while time.time() < end:
            if self.present():
                r = subprocess.run(["v4l2-ctl", "-d", self.device, "--all"],
                                   capture_output=True, timeout=20)
                if r.returncode == 0:
                    return True
            time.sleep(0.5)
        return False

    def free(self, retries=5):
        for _ in range(retries):
            if subprocess.run(["fuser", self.device], capture_output=True).returncode != 0:
                return True
            subprocess.run(["pkill", "-9", "-f", f"v4l2-ctl -d {self.device}"])
            time.sleep(2)
        return False

    def setup(self):
        for cmd in (
            ["v4l2-ctl", "-d", self.device, "--set-fmt-video",
             f"width={WIDTH},height={HEIGHT},pixelformat=YUYV"],
            ["v4l2-ctl", "-d", self.device, "-c", "auto_exposure=1"],
            ["v4l2-ctl", "-d", self.device, "-c", "exposure_time_absolute=100"],
            ["v4l2-ctl", "-d", self.device, "-c", "exposure_dynamic_framerate=1"],
        ):
            subprocess.run(cmd, check=True, capture_output=True, timeout=30)

    def start_stream(self):
        if self.FIFO.exists():
            self.FIFO.unlink()
        os.mkfifo(self.FIFO)
        self._proc = subprocess.Popen(
            ["v4l2-ctl", "-d", self.device, "--stream-mmap", f"--stream-count={2**31 - 1}",
             f"--stream-to={self.FIFO}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._fd = os.open(self.FIFO, os.O_RDONLY | os.O_NONBLOCK)
        self._buf = bytearray()

    def read_frame(self, timeout):
        """One complete raw frame, or None if it didn't arrive within `timeout`.
        Partial data is kept for the next call."""
        if self._fd is None:  # no stream (a recovery did not bring the camera back)
            time.sleep(min(timeout, 0.5))
            return None
        end = time.time() + timeout
        while len(self._buf) < RAW_FRAME_BYTES:
            left = end - time.time()
            if left <= 0:
                return None
            if not select.select([self._fd], [], [], left)[0]:
                return None
            try:
                chunk = os.read(self._fd, RAW_FRAME_BYTES - len(self._buf))
            except BlockingIOError:
                continue
            if chunk:
                self._buf += chunk
            else:
                time.sleep(0.05)  # writer not connected yet, or the stream ended
        frame = bytes(self._buf)
        self._buf = bytearray()
        return frame

    def stop_stream(self):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
            self._proc = None
        self.FIFO.unlink(missing_ok=True)
        self._buf = bytearray()


class Hardware:
    """The operations the acquisition loop needs, on the real board."""

    def __init__(self, device="/dev/video0", remoteproc="remoteproc1", firmware=None,
                 use_boost=True, load_firmware=True):
        self.camera = Camera(device)
        self.pru = Pru(remoteproc, firmware)
        self.boost = Boost() if use_boost else None
        self.load_firmware = load_firmware

    def boost_on(self):
        if self.boost:
            self.boost.on()

    def boost_off(self):
        if self.boost:
            self.boost.off()
            self.boost.close()

    def wait_camera(self, timeout):
        return self.camera.wait_present(timeout)

    def camera_setup(self):
        if not self.camera.free():
            raise RuntimeError(f"{self.camera.device} busy, could not clear")
        self.camera.setup()

    def triggers_start(self):
        if self.load_firmware:
            self.pru.start()
            time.sleep(1)

    def triggers_stop(self):
        self.pru.stop()

    def start_stream(self):
        self.camera.start_stream()

    def stop_stream(self):
        self.camera.stop_stream()

    def read_frame(self, timeout):
        return self.camera.read_frame(timeout)

    def power_cycle_camera(self):
        """Boost off, wait, boost on, and wait for the camera to come back.
        Returns True if it did."""
        if not self.boost:
            return self.camera.present()
        self.boost.off()
        self.camera.wait_gone(10)
        time.sleep(BOOST_OFF_SETTLE_S)
        self.boost.on()
        return self.camera.wait_present(30)


BOOSTS = {"boost": BOOST_LINE_NAME, "laser-boost": LASER_BOOST_LINE_NAME}


def _cli(argv):
    if len(argv) >= 2 and argv[0] in BOOSTS and argv[1] in ("on", "off", "status"):
        name, line = argv[0], BOOSTS[argv[0]]
        if argv[1] == "status":
            print("{} line:".format(name), subprocess.run(
                ["gpioinfo", "-c", "gpiochip2"], capture_output=True, text=True).stdout.split(
                    '"{}"'.format(line))[-1].split("\n")[0].strip())
            return 0
        b = Boost(line_name=line)
        (b.on if argv[1] == "on" else b.off)()
        b.close()
        print(name, argv[1])
        return 0
    if len(argv) >= 2 and argv[0] == "pru" and argv[1] in ("stop", "status"):
        p = Pru()
        if argv[1] == "stop":
            p.stop()
        print("PRU0:", p.state())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
