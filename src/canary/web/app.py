"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

What the web interface does, apart from speaking HTTP (issue #27).
"""
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import camera_lock
import optics
import thermal as thermal_mod
import clock
import auxdata
import datastore
import storage
from camera_lock import CameraBusy
from hardware import RATES_HZ, Hardware, check_rate
from web.branding import Branding
from web.collimate import CollimationService
from web.live import LiveCamera
from web.offset import OffsetService
from web.preview import PreviewService


WIFI_REQUEST = "/var/lib/canary-wifi/request.json"      # read, and checked again, by src/wifi/canary-wifi-apply (root)
WIFI_UNIT = "canary-wifi-apply.service"
SETTINGS_PATH = "/var/lib/canary/settings.json"      # what the Config page saves; survives reboots
AUTOSTART_MARKER = "/dev/shm/canary-autostart-done"  # in RAM, so it is gone after a reboot but not after a restart of this service
AUTOSTART_DELAY_S = 10.0                             # from the start of this service to the start of sampling
AUTOSTART_STATE_FILE = "/dev/shm/canary-autostart.json"   # read by the status LED program (canary/leds.py)
AUTOSTART_MIN_MV = 3600.0                            # no automatic start below the low-battery warning level
DEFAULT_AUTOSTART = {"enabled": False}
DEFAULT_SAMPLING_RATE_HZ = 1.0
SHUTDOWN_WORD = "shutdown"      # typed on the page to confirm
POWEROFF_DELAY_S = 1.5          # lets the answer reach the page before the services stop
CAN_POWEROFF_CACHE_S = 60.0


class CaptureInProgress(CameraBusy):
    """A capture requested from the page is already running."""


class ShutdownRefused(Exception):
    """The instrument is not set up to be powered off by the web service (the polkit rule in src/power)."""


class WifiChangeRefused(Exception):
    """A WiFi settings change cannot be applied from the page on this instrument (src/wifi/install.sh)."""


def valid_ssid(s):
    return isinstance(s, str) and 1 <= len(s) <= 32 and s.isascii() and not any(ord(c) < 32 or ord(c) == 127 for c in s)


def valid_passphrase(s):
    return isinstance(s, str) and 8 <= len(s) <= 63 and s.isascii() and all(32 <= ord(c) < 127 for c in s)


class ShutdownInProgress(Exception):
    """A shutdown has already been requested."""


def can_power_off():
    """Whether the login manager would power the board off for this user without a password (the polkit rule
    src/power/49-canary-power.rules), asked the way `systemctl poweroff` would be."""
    try:
        out = subprocess.run(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                              "org.freedesktop.login1.Manager", "CanPowerOff"],
                             capture_output=True, text=True, timeout=10).stdout
        return out.split('"')[1] == "yes"
    except (OSError, subprocess.SubprocessError, IndexError):
        return False


ACQUISITION_UNIT = "canary-acquisition@{:g}.service"      # src/acquisition: one instance per sampling rate
SERVICE_CACHE_S = 3.0


class AcquisitionError(Exception):
    """systemctl could not start or stop the acquisition service."""


class ThermalBlocked(AcquisitionError):
    """Sampling is not allowed now: the board is too warm while docked with the cell not full (thermal.py)."""


class AcquisitionNotInstalled(Exception):
    """The acquisition service template is not installed (src/acquisition/install.sh)."""


def run_systemctl(*args):
    return subprocess.run(["systemctl", "--no-ask-password", *args], capture_output=True, text=True, timeout=30)


def power_off():
    subprocess.run(["systemctl", "--no-ask-password", "poweroff"], check=True, timeout=60)


class WebApp:
    def __init__(self, collector, grabber, branding=None, clock_setter=clock.set_clock,
                 lock_path=camera_lock.LOCK_FILE, log=lambda m: print(m, file=sys.stderr, flush=True),
                 data_root=None, state_path="/dev/shm/canary-acquisition.json", preview_defaults=None, live_hw_factory=None,
                 live_limits=None, power_check=can_power_off, poweroff=power_off, poweroff_delay=POWEROFF_DELAY_S,
                 systemctl=run_systemctl, wifi_request=WIFI_REQUEST, settings_path=SETTINGS_PATH,
                 autostart_marker=AUTOSTART_MARKER, autostart_delay=AUTOSTART_DELAY_S, autostart_state_file=AUTOSTART_STATE_FILE, thermal=None):
        self.collector = collector
        self.thermal = thermal                # a thermal.ThermalGuard: no sampling is started while it blocks (None: no limit)
        self.grabber = grabber
        self.branding = branding or Branding()
        self.clock_setter = clock_setter
        self.lock_path = lock_path
        self.log = log
        self._data_root = data_root
        self.state_path = state_path
        self._index = None
        self._capture_lock = threading.Lock()
        self._latest = None
        self._systemctl = systemctl
        self._wifi_request = wifi_request
        self._wifi_ok = None
        self._service = None
        self._settings_path = settings_path
        self._autostart_marker = autostart_marker
        self._autostart_delay = autostart_delay
        self._autostart_state = {"state": "off", "error": None, "due": None}
        self._autostart_cancel = threading.Event()
        self._autostart_file = autostart_state_file
        self._power_check = power_check
        self._poweroff = poweroff
        self._poweroff_delay = poweroff_delay
        self._can_off = None
        self._shutting_down = False
        self._shutdown_lock = threading.Lock()
        self.preview = PreviewService(self, preview_defaults)
        # the live camera shares the camera lock with captures and acquisitions, and the capture's boost settle timing
        self.live = LiveCamera(live_hw_factory or getattr(grabber, "hw_factory", None) or Hardware, lock_path,
                               settle=getattr(grabber, "settle", None), battery=self._battery_mv,
                               settings=self.optics_settings, record_root=lambda: self.data_root, record_context=self._record_context,
                               **(live_limits or {}))
        self.collimate = CollimationService(self.live, defaults=lambda: self.preview.defaults)
        self.offset = OffsetService(self.live, defaults=lambda: self.preview.defaults, aux=self.aux_settings,
                                    store=lambda *a: auxdata.save_offset(*a, path=self._settings_path), forget=lambda: auxdata.clear_offset(self._settings_path),
                                    current=lambda: auxdata.load_offset(self._settings_path))

    def _record_context(self):
        """What the live camera's recording writes into each frame besides the pixels: the system ID, the auxiliary data and the sensor reader."""
        reader = getattr(self.grabber, "sensor_reader", None)
        sid = None
        try:
            sid, _ = getattr(self.grabber, "system_id_reader")()
        except Exception:
            pass
        return {"system_id": sid, "aux": auxdata.metadata(self.aux_settings()), "sensor_reader": reader}

    def status(self):
        out = dict(self.collector.collect())
        out["acquisition_service"] = self.acquisition_service()
        out["wifi_change"] = self.wifi_change_available()
        out["autostart"] = self.autostart_status()
        out["sampling"] = {"rate_hz": self.sampling_rate(), "aux": self.aux_settings()}
        cap = out.get("capacity")
        if cap and not cap.get("running"):            # what the free space holds at the saved sampling rate (a run in progress reports its own)
            cap["rate_hz"] = out["sampling"]["rate_hz"]
            cap["seconds"] = storage.seconds_at_rate(cap["frames"], cap["rate_hz"])
        out["can_shutdown"] = self.can_shutdown()
        out["shutting_down"] = self._shutting_down
        return out

    def acquisition_service(self):
        """{"installed": whether the service template is installed, "rate_hz": the rate of the running instance or None},
        looked at again after SERVICE_CACHE_S."""
        now = time.monotonic()
        if self._service is None or now - self._service[0] > SERVICE_CACHE_S:
            installed, rate = False, None
            try:
                installed = self._systemctl("cat", "canary-acquisition@.service").returncode == 0
                if installed:
                    states = self._systemctl("is-active", *[ACQUISITION_UNIT.format(r) for r in RATES_HZ]).stdout.split()
                    rate = next((r for r, s in zip(RATES_HZ, states) if s == "active"), None)
            except (OSError, subprocess.SubprocessError):
                pass
            self._service = (now, {"installed": installed, "rate_hz": rate})
        return self._service[1]

    def wifi_change_available(self):
        """Whether the page can change the WiFi settings here: the request folder is writable by this service and the root
        helper's unit is installed (src/wifi/install.sh). Looked at again after SERVICE_CACHE_S."""
        now = time.monotonic()
        if self._wifi_ok is None or now - self._wifi_ok[0] > SERVICE_CACHE_S:
            ok = False
            try:
                ok = (os.access(os.path.dirname(self._wifi_request), os.W_OK)
                      and self._systemctl("cat", WIFI_UNIT).returncode == 0)
            except (OSError, subprocess.SubprocessError):
                pass
            self._wifi_ok = (now, ok)
        return self._wifi_ok[1]

    def change_wifi(self, ssid=None, passphrase=None, repeat=None, source="unknown"):
        """Ask the root helper to change the WiFi name and/or passphrase and restart the access point a moment later
        (every client is disconnected). ValueError for a value that is not acceptable, WifiChangeRefused if it cannot
        be done here. The passphrase is never logged."""
        request = {}
        if ssid:
            if not valid_ssid(ssid):
                raise ValueError("the network name must be 1 to 32 printable ASCII characters")
            request["ssid"] = ssid
        if passphrase:
            if not valid_passphrase(passphrase):
                raise ValueError("the passphrase must be 8 to 63 printable ASCII characters")
            if passphrase != repeat:
                raise ValueError("the two passphrases are not the same")
            request["passphrase"] = passphrase
        if not request:
            raise ValueError("give a new network name and/or a new passphrase")
        self._wifi_ok = None
        if not self.wifi_change_available():
            raise WifiChangeRefused("the WiFi settings cannot be changed from the page on this instrument (src/wifi/install.sh)")
        path = self._wifi_request
        tmp = path + ".new"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(request))
        os.replace(tmp, path)
        r = self._systemctl("start", "--no-block", WIFI_UNIT)
        if r.returncode != 0:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise WifiChangeRefused("could not start the WiFi change: {}".format((r.stderr or r.stdout).strip() or "systemctl failed"))
        self.log("WiFi {} change requested by {}".format(" and ".join("name" if k == "ssid" else "passphrase" for k in request), source))

    # -- sampling at boot (the Config page) ------------------------------------------------------------------------
    def _read_settings(self):
        try:
            with open(self._settings_path) as f:
                settings = json.load(f)
            return settings if isinstance(settings, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_settings(self, settings):
        tmp = self._settings_path + ".new"
        with open(tmp, "w") as f:
            json.dump(settings, f)
        os.replace(tmp, self._settings_path)

    def sampling_rate(self):
        """The saved sampling rate (Hz), used by Start sampling and by sampling at boot: one of the selectable rates. An instrument that saved
        a rate for sampling at boot before there was a separate setting keeps that one."""
        settings = self._read_settings()
        for section in ("sampling", "autostart"):
            try:
                return check_rate(float(settings.get(section, {}).get("rate_hz")))
            except (ValueError, TypeError, AttributeError):
                continue
        return DEFAULT_SAMPLING_RATE_HZ

    def set_sampling_rate(self, rate_hz, source="unknown"):
        """Save the sampling rate. ValueError for a rate that is not offered."""
        rate = check_rate(float(rate_hz))
        settings = self._read_settings()
        settings["sampling"] = {"rate_hz": rate}
        self._write_settings(settings)
        self.log("sampling rate set to {:g} Hz by {}".format(rate, source))
        return rate

    def aux_settings(self):
        """The saved auxiliary data written into every image's metadata (auxdata.py)."""
        return auxdata.load(self._settings_path)

    def set_aux(self, values, source="unknown"):
        """Validate and save the auxiliary data; it applies from the next start of sampling. ValueError for a value that is not acceptable."""
        clean = auxdata.save(values, self._settings_path)
        self.log("auxiliary data set by {}: {}".format(source, auxdata.metadata(clean).rstrip(";") or "none"))
        return clean

    def autostart_settings(self):
        """{"enabled": bool, "rate_hz": the saved sampling rate}: what is saved, or the defaults."""
        out = dict(DEFAULT_AUTOSTART)
        saved = self._read_settings().get("autostart", {})
        if isinstance(saved, dict) and isinstance(saved.get("enabled"), bool):
            out["enabled"] = saved["enabled"]
        out["rate_hz"] = self.sampling_rate()
        return out

    def set_autostart(self, enabled, source="unknown"):
        """Save whether sampling starts by itself after a boot (at the saved sampling rate)."""
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be true or false")
        settings = self._read_settings()
        settings["autostart"] = {"enabled": enabled}
        self._write_settings(settings)
        self.log("sampling at boot {} set by {}".format("on" if enabled else "off", source))

    # -- laser and camera settings (the Config page) ---------------------------------------------------------------
    def optics_settings(self):
        """The saved laser current, laser pulse width and gain (optics.py), or the defaults."""
        return optics.load(self._settings_path)

    def set_optics(self, values, source="unknown"):
        """Validate and save the laser and camera settings; they apply from the next start of sampling or of the live camera.
        ValueError for a value that is missing or out of range."""
        clean = optics.save(values, self._settings_path)
        self.log("laser and camera settings set by {}: laser current {:g} %, pulse {:g} us, gain {}".format(
            source, clean["laser_duty"], clean["laser_pulse_us"], clean["gain"]))
        return clean

    # -- temperature limit while docked (the Config page; thermal.py) ----------------------------------------------
    def thermal_settings(self):
        """The effective temperature-limit settings (config file, then what the page saved), their defaults and limits."""
        cfg = thermal_mod.load_config(warn=lambda m: None, settings_path=self._settings_path)
        keys = thermal_mod.PAGE_KEYS
        return {"settings": {k: cfg[k] for k in keys}, "defaults": {k: thermal_mod.DEFAULTS[k] for k in keys},
                "limits": {k: list(thermal_mod.LIMITS[k]) for k in keys}}

    def set_thermal(self, values, source="unknown"):
        """Validate and save the temperature-limit settings; the guard reads them at its next poll. ValueError for a bad value."""
        clean = thermal_mod.save_settings(values, self._settings_path)
        self.log("temperature limit set by {}: stop {:g} C, resume {:g} C, applies below {:g} mV, dropped above {:g} mV".format(
            source, clean["STOP_C"], clean["RESUME_C"], clean["APPLY_BELOW_MV"], clean["RELEASE_ABOVE_MV"]))
        return clean

    def autostart_status(self):
        out = dict(self.autostart_settings())
        st = self._autostart_state
        out["state"] = st["state"]
        out["error"] = st["error"]
        out["seconds_left"] = None if st["due"] is None else max(0.0, round(st["due"] - time.monotonic(), 1))
        out["delay_s"] = self._autostart_delay
        return out

    def _autostart_set(self, **kw):
        """Change the autostart state and publish it for the status LEDs (best effort)."""
        self._autostart_state.update(**kw)
        if self._autostart_file:
            try:
                tmp = self._autostart_file + ".new"
                with open(tmp, "w") as f:
                    json.dump({"state": self._autostart_state["state"]}, f)
                os.replace(tmp, self._autostart_file)
            except OSError:
                pass

    def begin_autostart(self):
        """Called once when this service starts. After a boot (the marker in RAM is not there yet) and if the Config page
        has turned it on, sampling starts at the saved rate AUTOSTART_DELAY_S later; the settings are read again at that
        moment, so turning it off in between cancels it. A restart of this service (deploy.sh) leaves the marker, so it does
        not start sampling again."""
        done = os.path.exists(self._autostart_marker)
        try:
            with open(self._autostart_marker, "w"):
                pass
        except OSError:
            pass
        if done:
            self._autostart_set(state="off", error=None, due=None)
            return None
        if not self.autostart_settings()["enabled"]:
            return None
        self._autostart_set(state="waiting", error=None, due=time.monotonic() + self._autostart_delay)
        t = threading.Thread(target=self._autostart_run, daemon=True, name="autostart")
        t.start()
        return t

    def _autostart_run(self):
        if self._autostart_cancel.wait(self._autostart_delay):
            return
        st = self._autostart_state
        settings = self.autostart_settings()
        if not settings["enabled"]:
            self._autostart_set(state="off", due=None)
            self.log("sampling at boot was turned off before it started")
            return
        mv = self._battery_mv()
        if mv is not None and mv < AUTOSTART_MIN_MV:
            self._autostart_set(state="failed", error="battery low ({:.0f} mV)".format(mv), due=None)
            self.log("sampling at boot not started: " + st["error"])
            return
        try:
            self.start_acquisition(settings["rate_hz"], "boot (Config page setting)")
            self._autostart_set(state="started", error=None, due=None)
        except (CameraBusy, AcquisitionError, AcquisitionNotInstalled, ValueError) as exc:
            self._autostart_set(state="failed", error=str(exc), due=None)
            self.log("sampling at boot not started: {}".format(exc))

    def start_acquisition(self, rate_hz=None, source="unknown"):
        """Start sampling at one of the selectable rates, as a service that outlives the web interface. ValueError for
        another rate, CameraBusy if anything holds the camera (a capture, the live camera, a run), AcquisitionNotInstalled,
        AcquisitionError. No rate means the saved sampling rate."""
        rate = self.sampling_rate() if rate_hz is None else check_rate(float(rate_hz))
        if self.live.state != "stopped":
            raise CameraBusy("the live camera is running: stop it first")
        busy = self.acquiring()
        if busy:
            raise CameraBusy("the camera is in use by {}".format(busy))
        self._service = None
        if self.thermal is not None:
            st = self.thermal.poll_once()
            if st.get("blocked"):
                raise ThermalBlocked("sampling is not started: {}".format(st.get("reason")))
        if not self.acquisition_service()["installed"]:
            raise AcquisitionNotInstalled("the acquisition service is not installed on this instrument (src/acquisition/install.sh)")
        r = self._systemctl("start", ACQUISITION_UNIT.format(rate))
        self._service = None
        if r.returncode != 0:
            raise AcquisitionError("could not start sampling: {}".format((r.stderr or r.stdout).strip() or "systemctl failed"))
        self.log("sampling started at {:g} Hz at the request of {}".format(rate, source))

    def stop_acquisition(self, source="unknown"):
        """Stop the acquisition service (whichever rate); frames already written are kept."""
        self._service = None
        if self.acquisition_service()["rate_hz"] is None:
            return False
        r = self._systemctl("stop", *[ACQUISITION_UNIT.format(x) for x in RATES_HZ])
        self._service = None
        if r.returncode != 0:
            raise AcquisitionError("could not stop sampling: {}".format((r.stderr or r.stdout).strip() or "systemctl failed"))
        self.log("sampling stopped at the request of {}".format(source))
        return True

    def can_shutdown(self):
        now = time.monotonic()
        if self._can_off is None or now - self._can_off[0] > CAN_POWEROFF_CACHE_S:
            self._can_off = (now, bool(self._power_check()))
        return self._can_off[1]

    def shutdown(self, confirm, source="unknown"):
        """Stop the live camera cleanly and power the board off, a moment after this returns. `confirm` must be the
        typed word. ValueError if it is not, ShutdownRefused if the board may not be powered off from here,
        ShutdownInProgress if it is already going. Whatever is acquiring is stopped by the shutdown itself (the
        acquisition loop handles SIGTERM)."""
        if str(confirm).strip().lower() != SHUTDOWN_WORD:
            raise ValueError('type "{}" to confirm'.format(SHUTDOWN_WORD))
        self._can_off = None
        if not self.can_shutdown():
            raise ShutdownRefused("this instrument is not set up to be shut down from the page (see src/power/install.sh)")
        with self._shutdown_lock:
            if self._shutting_down:
                raise ShutdownInProgress("the instrument is already shutting down")
            self._shutting_down = True
        self.log("shutdown requested by {}".format(source))
        threading.Thread(target=self._power_off_soon, daemon=True, name="shutdown").start()

    def _power_off_soon(self):
        time.sleep(self._poweroff_delay)
        try:
            self.live.shutdown()          # the camera supply and triggers off first
        except Exception as exc:
            self.log("live camera did not stop cleanly before the shutdown: {}".format(exc))
        try:
            self._poweroff()
        except Exception as exc:
            self.log("power-off failed: {}".format(exc))
            self._shutting_down = False

    def _battery_mv(self):
        try:
            return self.collector.collect().get("battery_mv")
        except Exception:
            return None

    def capture(self):
        """Take an image and keep it as the latest; returns its metadata."""
        if not self._capture_lock.acquire(blocking=False):
            raise CaptureInProgress("a capture is already in progress")
        try:
            self._latest = self.grabber.grab()
            return self._latest.meta
        finally:
            self._capture_lock.release()

    def set_clock(self, unix_time, source="unknown"):
        """Set the system clock and the RTC (UTC). Refused while the camera is in use, because
        a jump in the time would break the frames' timestamps. Raises ValueError for an
        implausible time, clock.ClockError if the clock cannot be set, CameraBusy if busy."""
        t = clock.check_time(unix_time)
        if camera_lock.is_held(self.lock_path):
            holder = camera_lock.describe_holder(self.lock_path) or "another process"
            raise CameraBusy("the clock cannot be set while the camera is in use by {}".format(holder))
        result = self.clock_setter(t)
        self.log("clock set from {} to {} UTC (was {} UTC){}".format(
            source, _utc(result["system_after_unix"]), _utc(result["system_before_unix"]),
            "; RTC: " + result["rtc_error"] if result["rtc_error"] else "; RTC written"))
        return result

    @property
    def data_root(self):
        """The data store, resolved each time so the page follows it when it is created or moved
        (a fixed value, if one was given)."""
        return Path(self._data_root) if self._data_root else datastore.default_output_root()

    def acquiring(self):
        """The holder's description while something holds the camera (an acquisition or a capture), else None."""
        if camera_lock.is_held(self.lock_path):
            return camera_lock.describe_holder(self.lock_path) or "another process"
        return None

    def active_run(self):
        """Name of the run being written, if an acquisition is running."""
        if not camera_lock.is_held(self.lock_path):
            return None
        try:
            import json
            with open(self.state_path) as f:
                state = json.load(f)
        except (OSError, ValueError):
            return None
        return os.path.basename(state.get("output_dir") or "") if state.get("running") else None

    def runs(self):
        """The data store's runs, newest first, and whether downloads are paused."""
        busy = self.acquiring()
        try:
            import pwd
            pwd.getpwnam(datastore.SFTP_USER)
            sftp = datastore.SFTP_USER
        except (KeyError, ImportError):
            sftp = None
        root = self.data_root
        if self._index is None or self._index.root != root:
            self._index = datastore.RunIndex(root)
        return {"root": str(root), "runs": self._index.runs(active=self.active_run()),
                "paused": busy, "sftp_user": sftp}

    def delete_run(self, run, source="unknown"):
        """Delete a run from the data store. Refused while the camera is in use (the run being
        written could be the one asked for). Raises CameraBusy, FileNotFoundError, datastore.NotDataError."""
        busy = self.acquiring()
        if busy:
            raise CameraBusy("data cannot be deleted while the camera is in use by {}".format(busy))
        result = datastore.delete_run(self.data_root, run)
        self.log("deleted run {} ({} frames, {:.1f} MB) at the request of {}".format(
            run, result["frames"], result["bytes"] / 1e6, source))
        return result

    def run_dates(self):
        """The UTC dates on which runs in the data store started, with their run counts."""
        return datastore.run_dates(self.data_root)

    def delete_runs_between(self, date_from, date_to, dry_run=False, source="unknown"):
        """Delete every run that started from `date_from` to the end of `date_to` (UTC, YYYY-MM-DD), or only count them (dry_run). Refused while the camera is in use unless dry_run.
        Raises CameraBusy, ValueError (a bad date)."""
        if not dry_run:
            busy = self.acquiring()
            if busy:
                raise CameraBusy("data cannot be deleted while the camera is in use by {}".format(busy))
        result = datastore.delete_runs_between(self.data_root, date_from, date_to, dry_run)
        if not dry_run:
            self.log("deleted {} runs started from {} to {} ({} frames, {:.1f} MB; {} left alone) at the request of {}".format(
                result["runs"], date_from, date_to, result["frames"], result["bytes"] / 1e6, len(result["left"]), source))
        return result

    def latest(self):
        """The latest Capture, or None."""
        return self._latest


def _utc(unix):
    return datetime.fromtimestamp(unix, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
