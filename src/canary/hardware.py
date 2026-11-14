#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Hardware access for the acquisition loop (issue #32): the U1V11F5 boost
enable that powers the camera (P2.06, GPIO line "P2.06"), the laser current-set
PWM (P1.36), the PRU0 trigger firmware, and the USB camera stream. None of it needs root: the
`canary` user is in the `gpio` group, which owns the GPIO chips and the PRU
remoteproc files.

A boost's enable line holds the last value written to it after the process
that set it exits (observed on the bench for the camera boost), so a crash or
SIGKILL leaves the boost in whatever state it was in. The acquisition loop
switches the camera boost off on every normal exit path; for any other case
the same module is a command-line tool. `boost on` stays on after the command
returns, until `boost off`:

    python3 hardware.py boost on|off|status
    python3 hardware.py pru stop|park|status   (park clears the outputs first; a plain stop leaves PLUS as it was)
    python3 hardware.py pwm zero|status|set PERCENT
    python3 hardware.py safe

The laser driver (hardware/electronics/laser-driver) emits only while all of three things are true: the camera boost is
on (it powers the driver), the laser current-set PWM (P1.36) is above zero, and the PRU's PLUS output (P2.02) is high.
Each of them keeps its last state after the program that set it exits, so a crash can leave any of them set. `safe` puts
all three into the state they have at boot: the PWM at duty 0 and disabled, the PRU stopped with its outputs low (a plain stop would leave PLUS stuck high), the boost off. The PWM is
always zeroed; the PRU and the boost are left alone while another process holds the camera lock (they belong to it).
The services run `safe` when they stop for any reason (ExecStopPost), and a boot unit runs it once.
"""
import os
import re
import select
import struct
import subprocess
import sys
import time
from pathlib import Path

WIDTH = 1280
PIXEL_UM = 3.0      # the OV9281's pixel pitch, micrometres: written into every frame's metadata (acquisition.py, web/capture.py)
HEIGHT = 720   # the camera is run in its 1280 x 720 mode (the top 720 of the sensor's 800 rows, same pixel scale): at 1280 x 800 and
                # exposures of 3 ms or less the OV9281 camera starts sending truncated frames after about 27 frames, which the uvcvideo
                # driver silently drops (2026-10-22: stalls and recoveries); the 720-line mode is complete and steady at 100 us
RAW_FRAME_BYTES = WIDTH * HEIGHT * 2  # YUYV from v4l2-ctl


def y_plane(frame):
    """The 8-bit pixels of a raw YUYV frame, rotated by 180 degrees so that the stored image is as seen from the camera end (looking at
    the scene): the sensor's own readout is rotated 180 degrees from that (bench-checked 2026-11-14 with shadows on the bare sensor).
    A 180 degree rotation of row-major pixels is the reversal of the byte order, so one reversed slice does both jobs."""
    return bytes(frame[-2::-2])

# Selectable sampling rates (issue #31). The PRU trigger period is a compile-time constant, so there is one firmware per
# trigger rate (src/pru/camera_trigger/Makefile): camera_trigger.out is 5 Hz, the others camera_trigger_<tag>.out. The
# camera delivers no frames once its trigger period passes about 5 s (bench test 2026-10-16: 5 s works; 6, 7, 7.5 and 10 s
# give none), so 0.1 Hz is every fifth frame of the 0.5 Hz trigger. rate -> (trigger firmware tag, keep 1 frame in N).
RATES_HZ = (5.0, 1.0, 0.5, 0.1)
RATE_PLAN = {5.0: (None, 1), 1.0: ("1hz", 1), 0.5: ("0p5hz", 1), 0.1: ("0p5hz", 5)}


def laser_iterations(us):
    """A time in microseconds as the PRU's delay-loop iterations (resolution 40 ns)."""
    return int(round(us * 1000.0 / LASER_NS_PER_ITERATION))


def check_laser_timing(offset_us, pulse_us):
    """The (offset, pulse) in microseconds as the PRU will run them, on its 40 ns grid; ValueError if outside the limits
    the firmware enforces (pulse at most 100 us; offset after the camera trigger's pulse)."""
    offset_us, pulse_us = float(offset_us), float(pulse_us)
    if not LASER_OFFSET_MIN_US <= offset_us <= 1.0e6:
        raise ValueError("the laser offset must be between {:g} us and 1 s".format(LASER_OFFSET_MIN_US))
    if not 0.04 <= pulse_us <= LASER_PULSE_MAX_US:
        raise ValueError("the laser pulse must be between 0.04 and {:g} us".format(LASER_PULSE_MAX_US))
    return (laser_iterations(offset_us) * LASER_NS_PER_ITERATION / 1000.0,
            laser_iterations(pulse_us) * LASER_NS_PER_ITERATION / 1000.0)


def patch_laser_timing(src, dst, offset_us, pulse_us):
    """Write a copy of the PRU firmware image `src` to `dst` with the laser offset and pulse width set (microseconds). The
    two values sit between marker words in the image (laser_params in camera_trigger/main.c); the firmware itself keeps
    them within safe limits. ValueError if they are out of range or the image has no such block."""
    check_laser_timing(offset_us, pulse_us)
    image = Path(src).read_bytes()
    block = re.compile(re.escape(struct.pack("<I", LASER_MARKER_A)) + b".{8}" + re.escape(struct.pack("<I", LASER_MARKER_B)),
                       re.DOTALL)
    hits = [m.start() for m in block.finditer(image)]
    if not hits:
        raise ValueError("{} has no laser timing block (build the camera trigger firmware again)".format(src))
    patched = bytearray(image)
    for at in hits:
        struct.pack_into("<II", patched, at + 4, laser_iterations(offset_us), laser_iterations(pulse_us))
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_bytes(bytes(patched))
    return len(hits)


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
BOOST_CHIP = "/dev/gpiochip2"
BOOST_OFF_SETTLE_S = 3.0  # time with the boost off before switching it on again
PARK_SETTLE_S = 0.3  # time the parking firmware runs before the PRU is stopped
REMOTEPROC_DIR = Path("/sys/class/remoteproc")
# The laser current-set PWM: EHRPWM2_A on header pin P1.36 (23020000.pwm, pwmchip1, channel 0), filtered on the laser driver
# board into the voltage that sets the peak current. CANARY_PWM_DIR points the tests at a fake sysfs tree.
PWM_DIR = Path(os.environ.get("CANARY_PWM_DIR", "/sys/class/pwm"))
PWM_CHIP = "pwmchip1"
PWM_CHANNEL = 0
PWM_PERIOD_NS = 10000  # 100 kHz
# Ceiling for the laser current-set PWM, in percent duty. The laser module (LaserTree LT-660030-SM-FC) is rated 70 mA (its test report of
# 2026-11-05, which gives no maximum or pulsed rating). On the finished laser driver board (R4 = 10 ohm, LED load) duty 60 % gave about 56 mA
# and 70 % about 72 mA, so 60 % keeps the peak current below the rating with a margin for the difference between that load and the diode.
# Raising it takes a code change, after the current has been measured with the module.
LASER_MAX_DUTY_PERCENT = 60.0
# The laser pulse the camera_trigger firmware sends (src/pru/camera_trigger/main.c; keep in step with it).
LASER_PULSE_US = 5.0       # defaults; both can be changed per run (patch_laser_timing)
LASER_OFFSET_US = 1350.0   # the middle of the camera's exposure window (about 1.25 to 1.45 ms after the trigger at the minimum exposure, measured 2026-10-20)
LASER_NS_PER_ITERATION = 40  # the PRU delay loop's calibrated step (src/pru/camera_trigger/main.c), so the timing's resolution
LASER_PULSE_MAX_US = 100.0   # the firmware never sends a wider pulse
LASER_OFFSET_MIN_US = 12.0   # just after the camera trigger's 10 us pulse
EXPOSURE_DEFAULT_US = 10000  # the camera takes the exposure in units of 100 us (v4l2 exposure_time_absolute 1 to 5000)
EXPOSURE_MIN_US = 100
EXPOSURE_MAX_US = 500000
GAIN_DEFAULT = 0   # the camera's gain control, 0 to 100 (v4l2 `gain`); more gain raises the noise with the signal
GAIN_MAX = 100
LASER_MARKER_A = 0x4C415331  # the marker words around laser_params in the firmware
LASER_MARKER_B = 0x31534C41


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


class LaserCurrentPwm:
    """The PWM that sets the laser's peak current. Duty 0 means no current whatever PLUS does (the driver board's R2
    holds the control voltage at 0 V when the PWM is zero, disabled, or not exported at all)."""

    def __init__(self, pwm_dir=None, chip=PWM_CHIP, channel=PWM_CHANNEL, max_percent=LASER_MAX_DUTY_PERCENT):
        self.dir = Path(pwm_dir if pwm_dir is not None else PWM_DIR) / chip / "pwm{}".format(channel)
        self.max_percent = max_percent

    def exported(self):
        return self.dir.is_dir()

    def zero(self):
        """Duty 0 and disabled. True if the channel is now safe (zeroed, or not exported so the pin is idle); False if it
        is exported and could not be written. Never raises."""
        if not self.exported():
            return True
        ok = True
        for name in ("duty_cycle", "enable"):
            try:
                (self.dir / name).write_text("0")
            except OSError:
                ok = False
        return ok

    def set(self, percent):
        """Set the duty cycle in percent (0 to LASER_MAX_DUTY_PERCENT) at 100 kHz and enable the channel, exporting it first if
        needed. 0 is the same as zero(). ValueError outside that range (nothing is written); OSError if sysfs cannot be written or
        the channel does not appear."""
        percent = float(percent)
        if not 0.0 <= percent <= self.max_percent:
            raise ValueError("the laser duty must be between 0 and {:g} percent".format(self.max_percent))
        if percent == 0.0:
            if not self.zero():
                raise OSError("could not zero the laser current PWM")
            return
        if not self.exported():
            (self.dir.parent / "export").write_text(str(int(self.dir.name[3:])))
            for _ in range(20):
                if self.exported():
                    break
                time.sleep(0.05)
            if not self.exported():
                raise OSError("the PWM channel {} did not appear".format(self.dir))
        # the files of a newly exported channel are not writable for the canary user at first (PermissionError seen on the first laser
        # run after a boot), so wait for them to become writable
        for _ in range(60):
            if all(os.access(self.dir / name, os.W_OK) for name in ("duty_cycle", "period", "enable")):
                break
            time.sleep(0.05)
        (self.dir / "duty_cycle").write_text("0")  # a period shorter than the old duty is refused
        (self.dir / "period").write_text(str(PWM_PERIOD_NS))
        (self.dir / "duty_cycle").write_text(str(int(round(PWM_PERIOD_NS * percent / 100.0))))
        (self.dir / "enable").write_text("1")

    def state(self):
        """'not exported', or 'duty D ns, enabled E' as read from sysfs."""
        if not self.exported():
            return "not exported"
        try:
            return "duty {} ns, enabled {}".format((self.dir / "duty_cycle").read_text().strip(),
                                                   (self.dir / "enable").read_text().strip())
        except OSError:
            return "unreadable"


class Pru:
    """PRU0 trigger firmware, loaded and stopped through remoteproc."""

    def __init__(self, remoteproc="remoteproc1", firmware=None):
        self.remoteproc = remoteproc
        self.firmware = firmware
        here = Path(__file__).resolve()
        self._load_sh = here.parents[1] / "pru" / "load.sh"
        self.default_firmware = here.parents[1] / "pru" / "camera_trigger" / "camera_trigger.out"
        self.park_firmware = here.parents[1] / "pru" / "plus_low" / "plus_low.out"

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

    def park(self):
        """Stop the PRU with its outputs low. A stopped PRU keeps its output register as it was (bench test 2026-10-20: PLUS
        held high stayed at 3.3 V after a plain stop), so the parking firmware, which clears the outputs, is run first.
        Returns True if the outputs were forced low; if that firmware has not been built or will not load, the PRU is
        still stopped and False is returned."""
        fw = self.park_firmware
        ok = False
        if fw.is_file():
            try:
                subprocess.run(["bash", str(self._load_sh), str(fw), self.remoteproc], check=True, capture_output=True)
                time.sleep(PARK_SETTLE_S)
                ok = True
            except (OSError, subprocess.CalledProcessError):
                ok = False
        self.stop()
        return ok

    def state(self):
        try:
            return (REMOTEPROC_DIR / self.remoteproc / "state").read_text().strip()
        except OSError:
            return "unknown"


class Camera:
    """USB camera streamed through v4l2-ctl into a FIFO, read with timeouts."""

    FIFO = Path("/tmp/canary_acquisition.fifo")

    def __init__(self, device="/dev/video0", exposure_us=EXPOSURE_DEFAULT_US, gain=GAIN_DEFAULT):
        self.device = device
        self.exposure_us = exposure_us
        self.gain = gain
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

    def set_exposure_us(self, exposure_us):
        """Change the exposure of a camera that is already set up (rounded to the camera's 100 us step)."""
        self.exposure_us = exposure_us
        subprocess.run(["v4l2-ctl", "-d", self.device, "-c",
                        "exposure_time_absolute={}".format(max(1, int(round(exposure_us / 100.0))))],
                       check=True, capture_output=True, timeout=30)

    def setup(self):
        for cmd in (
            ["v4l2-ctl", "-d", self.device, "--set-fmt-video",
             f"width={WIDTH},height={HEIGHT},pixelformat=YUYV"],
            ["v4l2-ctl", "-d", self.device, "-c", "auto_exposure=1"],
            ["v4l2-ctl", "-d", self.device, "-c", "exposure_time_absolute={}".format(max(1, int(round(self.exposure_us / 100.0))))],
            ["v4l2-ctl", "-d", self.device, "-c", "exposure_dynamic_framerate=1"],
            ["v4l2-ctl", "-d", self.device, "-c", "gain={}".format(int(self.gain))],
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
                 use_boost=True, load_firmware=True, exposure_us=EXPOSURE_DEFAULT_US, gain=GAIN_DEFAULT):
        self.camera = Camera(device, exposure_us, gain)
        self.pru = Pru(remoteproc, firmware)
        self.boost = Boost() if use_boost else None
        self.laser_pwm = LaserCurrentPwm()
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

    def laser_set(self, percent):
        """Set the laser current-set PWM (percent duty, at most LASER_MAX_DUTY_PERCENT). With the PRU's PLUS pulses and the camera
        boost on, the laser then emits at that peak current; 0 means no current."""
        self.laser_pwm.set(percent)

    def triggers_start(self):
        self.laser_pwm.zero()  # a setting left by an earlier run must not carry into this one
        if self.load_firmware:
            self.pru.park()  # nor an output left high by an earlier run
            self.pru.start()
            time.sleep(1)

    def triggers_stop(self):
        self.laser_pwm.zero()  # first: with the current-set at zero a stuck PLUS output cannot emit
        self.pru.park()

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


BOOSTS = {"boost": BOOST_LINE_NAME}


def safe_state(lock_path=None):
    """Put the laser path into its boot state: PWM at 0 and disabled, PRU stopped, camera boost off. The PWM is always
    zeroed; the PRU and the boost are left to the process that holds the camera lock. Returns (lines to print, True if
    the PWM is safe)."""
    import camera_lock

    out = []
    pwm = LaserCurrentPwm()
    pwm_ok = pwm.zero()
    out.append("laser current PWM: {}".format(pwm.state() if pwm_ok else "COULD NOT BE ZEROED ({})".format(pwm.state())))
    held = camera_lock.is_held(lock_path or camera_lock.LOCK_FILE)
    if held:
        out.append("camera in use by {}: PRU and boost left to it".format(
            camera_lock.describe_holder(lock_path or camera_lock.LOCK_FILE) or "another process"))
        return out, pwm_ok
    pru = Pru()
    low = pru.park()
    out.append("PRU0: {}, outputs {}".format(pru.state(), "forced low" if low else "NOT forced low (plus_low.out missing or would not load)"))
    try:
        b = Boost()
        b.off()
        b.close()
        out.append("boost: off")
    except Exception as e:  # no gpiod on a development machine, or the line is busy
        out.append("boost: could not be switched off ({})".format(e))
    return out, pwm_ok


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
    if len(argv) >= 2 and argv[0] == "pru" and argv[1] in ("stop", "park", "status"):
        p = Pru()
        if argv[1] == "stop":
            p.stop()
        elif argv[1] == "park":
            print("outputs forced low:", p.park())
        print("PRU0:", p.state())
        return 0
    if len(argv) == 3 and argv[:2] == ["pwm", "set"]:
        pwm = LaserCurrentPwm()
        try:
            pwm.set(argv[2])
        except (ValueError, OSError) as e:
            print("laser current PWM not set:", e)
            return 1
        print("laser current PWM:", pwm.state())
        return 0
    if len(argv) >= 2 and argv[0] == "pwm" and argv[1] in ("zero", "status"):
        pwm = LaserCurrentPwm()
        ok = pwm.zero() if argv[1] == "zero" else True
        print("laser current PWM:", pwm.state())
        return 0 if ok else 1
    if argv == ["safe"]:
        lines, ok = safe_state()
        print("\n".join(lines))
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
