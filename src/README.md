<!--
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# CANARY firmware and processing software

Processing software and PocketBeagle 2 firmware for CANARY, licensed
GPL-3.0-or-later (see [../LICENSING.md](../LICENSING.md)).

## Layout

- `pru/` — PRU firmware (camera and laser trigger, and the laser parking firmware)
- `canary/` — application code running on the A53 cores (acquisition loop, web
  interface), its tests and bench tools
- `acquisition/`, `console/`, `data/`, `leds/`, `power/`, `rtc/`, `system/`,
  `web/`, `wifi/` — services, device-tree overlays and their installers, run by
  `provision.sh`
- `image/` — builds a [prepared microSD card](image/README.md) that provisions itself
- `scripts/` — development tooling (not deployed to the board)

## Build

Code builds on the PocketBeagle 2 itself.

```bash
src/scripts/deploy.sh          # rsync src/ to the board
ssh canary@192.168.4.1
```

The default address, 192.168.4.1, is the board's WiFi access point, so the
development machine must be joined to the `CANARY-xxxx` network. A freshly
flashed board has no access point until it has been provisioned; deploy over
the USB tether instead, which is at 192.168.7.2 when the board boots its
`canary` entry:
`CANARY_BOARD=canary@192.168.7.2 src/scripts/deploy.sh`.

## Provisioning

A [prepared card](image/README.md) does this by itself. On a freshly-flashed board, after deploying, run once on the board:

```bash
sudo ~/canary-src/provision.sh
sudo reboot
```

This sets up the serial console autologin, sudo-free PRU access, the
device-tree overlays (PRU triggers, boost enable pin and DS3231 RTC), a
second boot entry, `canary-wifi` (the default), with the USB-C port in host
mode for the WiFi dongle; the `canary` entry keeps the USB tether and is
chosen at the boot menu on the serial console; the WiFi
access point service (settings in `/etc/canary/wifi.conf`), and
the low-battery monitor with its power-off permission (settings and ADC
calibration in `/etc/canary/battery.conf`), and system settings (10 s
service stop timeout, unused stock services disabled, PMIC power-off hook, the
system ID and hostname service, the web interface service with nginx in front of
it on port 80, the data store and its read-only SFTP account), the status LEDs,
a boot menu with only the two CANARY entries, and removal of unused stock
packages. It is safe to re-run.

### RTL8188EUS dongle (USB ID 0bda:8179)

The kernel's own driver for this dongle (`rtl8xxxu`) cannot run an access point, so it needs an out-of-tree module. A prebuilt `8188eu.ko` and its `.sha256`
file are attached to the releases of `github.com/nimmo-smith-technologies/rtl8188eus` (release `nst-ap-1` is built for kernel 6.12.57-ti-arm64-r58, the
kernel of the pinned image; the source is the `nst-ap` branch of that repository). A module loads only on the exact kernel it was built for, and the installer
refuses one built for another kernel. Dongles that the kernel supports as access points (for example the RTL8822BU) need none of this.

Install it over the USB tether, in the same session as provisioning and before the reboot (after the reboot the USB-C port is in host mode and the tether is gone), once the source tree is on
the board in `~/canary-src` (see above). From a terminal on the development machine (`scp` and `ssh` are included with Windows 10 and later, macOS and Linux), with the module and its `.sha256` file downloaded:

```bash
scp 8188eu.ko 8188eu.ko.sha256 canary@192.168.7.2:
ssh canary@192.168.7.2
sudo ~/canary-src/provision.sh
sudo ~/canary-src/wifi/install-driver.sh ~/8188eu.ko
sudo reboot
```

After a kernel update the module must be replaced by one built for the new kernel; until then the access point does not start.

## Web interface

The instrument's web interface (issue #27) is at `http://canary-22e5.local/` (with
the unit's own suffix), or `http://192.168.4.1/` when the name does not resolve. It
has four pages, linked under the logo. **Status** shows the system ID, time, battery, the board temperature (the DS3231 RTC on the
underside of the PCB, so it follows the board and not the cell or the air; read at all times and coloured green below 40 °C, amber from 40 °C and red from 50 °C), storage, absolute pressure,
temperature (the external sensor, not read while the camera is running), acquisition state and WiFi, and starts and stops sampling. **Preview** takes a triggered image or shows a
recorded frame and reconstructs it one plane at a time (see Preview below); a captured image is a PNG
with the frame metadata embedded. **Data** lists the recorded runs and downloads or
deletes them (see Data store and downloads). **Config** holds the settings, in this order: Power (shutdown, below), Sampling
rate (one of four), Sampling at boot, Image information (refractive index, path length, station ID and note), Laser and camera,
Temperature limit while docked, Clock (set from the device in use), WiFi settings (name and passphrase), and links to the
Collimation and Offset pages.
There is no login: the WiFi passphrase
is the only protection.

`canary/web/server.py` uses only the Python standard library (apart from the preview below); the pages are plain
HTML, CSS and JavaScript. `web/install.sh` installs the `canary-web` service
(listening on 127.0.0.1:8080, run from the deployed tree: `deploy.sh` restarts it,
which the `canary` user may do without a password through a polkit rule that
`web/install.sh` installs) and an nginx site that passes port 80 to it. To run it by hand during development:

```bash
python3 canary/web/server.py --port 8080      # then http://192.168.4.1:8080/
```

The page shows the CANARY logo and a trademark notice by default, read from
`~/canary-src/branding/` (copied from `docs/branding` by `deploy.sh`); a build
that the trademark policy does not cover replaces them, and the brand prefix of the WiFi
name, hostname and system ID, in `/etc/canary/branding/` (see
[../docs/branding/README.md](../docs/branding/README.md)). No logo or notice text
is held in `canary/web/`. **Temperature guard (docked).** The cell may be charged only up to 45 C and the charger cannot be switched off, so while the
instrument is docked (the dock-sense input reads above 500 counts) and the battery's 60 s mean is below 4.15 V, sampling does not
start when the board (the DS3231 RTC, just above the cell) is at 44 C or more, and a running sample stops cleanly there
(`events.log`: "temperature: ...", exit status 6, the warning LED fast-blinks); it can start again below 41 C. At 4.17 V and above
(a full cell) or undocked there is no limit from this rule. The Status page shows the state, and `canary/thermal.py` is the
guard (settings in `/etc/canary/thermal.conf`: STOP_C, RESUME_C, APPLY_BELOW_MV, RELEASE_ABOVE_MV, DOCK_MIN_COUNTS, MEAN_S; the first four are also set on the Config page, saved in `settings.json`, which overrides the file, and are read at every poll;
`--no-thermal-guard` on `acquisition.py` turns it off). The cell has no temperature sensor: the board reading and the
battery voltage are proxies (2026-11-26 measurements: idle 37.25 C and sampling about 43 to 44 C in a 21 C room, with the
board about 16 C (idle) to 22 C (sampling) above the room).

A phone's "Add to Home Screen" takes its icon from
`/apple-touch-icon.png` (a 180 x 180 pixel PNG, `apple-touch-icon.png` in the same
folders; iOS does not use the SVG icon) and its name from the brand title; a phone keeps
the icon it was given when the page was added.

The instrument runs and records UTC throughout: the time zone is `Etc/UTC` (set by
`system/install.sh`), the DS3231 holds UTC, and frame timestamps are UTC epoch
seconds. When the clock on the page differs from the device's by more than 10 s, the
page offers to set the instrument's clock from the device. `POST /api/clock` sets the
system clock, then writes the DS3231 over I2C on a second boundary, clears its
oscillator-stop flag and reads it back (`canary/clock.py`). The service holds only
`CAP_SYS_TIME` for this, so no root is needed. It is refused while the camera is in
use, because a jump in the time would break the frames' timestamps.

The camera, the PRU triggers and the camera boost have one owner at a time: a
lock in `/run/lock` is held by the acquisition loop or by a capture. A capture
requested during an acquisition is refused (HTTP 409), and an acquisition
started during a capture exits with status 4. While acquiring, the page shows
the acquisition's own state, which it publishes to
`/dev/shm/canary-acquisition.json`. A capture uses the camera supply and the
camera trigger only; the laser current stays at zero, so the image is not
laser-illuminated.

### Laser safe state

The laser driver emits only while the camera boost is on (it powers the driver), the current-set PWM (P1.36, `pwmchip1`) is above
zero, and the PRU's PLUS output (P2.02) is high. Each of the three keeps its last state after the process that set it exits, and a
stopped PRU leaves PLUS as it was (bench test 2026-10-20: PLUS held high by a test firmware stayed at 3.3 V after a plain
`remoteproc` stop). `canary/hardware.py safe` puts all three into their boot state: the PWM at duty 0 and disabled, the PRU
parked (`pru/plus_low` clears the outputs, then the PRU is stopped), and the boost off. While another process holds the camera
lock only the PWM is zeroed. Stopping or starting the triggers (the acquisition loop, captures, the live camera) zeroes the PWM and
parks the PRU, the acquisition and web services run `safe` on every stop (`ExecStopPost`, which covers a crash or SIGKILL), and
`canary-laser-safe.service` runs it once at boot. The PRU parking firmware is built on the board like the others
(`make` in `pru/plus_low`); without it the PRU is only stopped and `safe` says so. Installing the units needs root: `sudo
power/install.sh` (the boot unit), `sudo acquisition/install.sh` and `sudo web/install.sh` (the `ExecStopPost` lines). Bench checks (2026-10-20): `safe` run with nothing active, with the PWM at 50%, and with the camera lock held by another process
(only the PWM was zeroed); a SIGKILL of a running acquisition with the PWM set by hand during the run (the stop hook zeroed the
PWM, parked the PRU and switched the boost off); and P2.02 on a scope after `pru park` (0 V; a plain stop left it at 3.3 V). The
acquisition did not yet drive the laser when these checks were made, so they exercise the state handling, not any emission; the PWM and
PRU were set by hand and PLUS stayed low.

### Laser and exposure settings

The camera trigger firmware (`pru/camera_trigger`) also pulses the laser driver's PLUS input (P2.02) once per frame, a set time after
the camera trigger (P2.04). Whether the laser emits is the current-set PWM: it stays at zero unless a run sets a duty. The laser current, the
pulse width (at most 1 µs there) and the camera gain are saved by the Config page's "Laser and camera" section (`canary/optics.py`, in the settings file with
the sampling-at-boot setting; defaults 60 %, 0.2 µs and 0) and are used by sampling (the `canary-acquisition@` service passes no options)
and by the live camera, from their next start. The exposure is not a setting: it is the shortest (100) whenever the laser is on. A
longer pulse raises the signal against room light. Options of `canary/acquisition.py`, which override the saved values for a run (run by hand over ssh):

| Option | Default | Meaning |
|---|---|---|
| `--laser-duty PERCENT` | the saved setting (60) | PWM duty, 0 to 60 (`LASER_MAX_DUTY_PERCENT` in `canary/hardware.py`: the laser module is rated 70 mA, and 60 % gave about 56 mA on the driver board with an LED load; see `hardware/electronics/laser-driver/README.md`); 0 keeps the laser off |
| `--laser-offset-us US` | 1350 | PLUS rising edge after the camera trigger's rising edge (12 µs to 1 s, 40 ns steps); 1350 is the middle of the camera's exposure window at the minimum exposure |
| `--laser-pulse-us US` | the saved setting (0.2) | PLUS width (0.04 to 100 µs, 40 ns steps) |
| `--exposure-us US` | 100 with the laser on, 10000 without | camera exposure setting, rounded to the camera's 100 µs step (100 to 500000); the real exposure is about 1.7 times the setting (200 µs at the minimum) |
| `--gain N` | the saved setting (0) | camera gain control (0 to 100); raises the noise as well as the signal |

The offset and width are not compiled in: they are two values in the firmware image (`laser_params`, between marker words), and
`hardware.py patch_laser_timing()` writes them into a copy of the image that is loaded for the run; the firmware keeps them inside
limits whatever it is given (pulse at most 100 µs, ending 10 µs before the next trigger), so the values can be tuned without
rebuilding. The PRU memory cannot be read back as the `canary` user (`/dev/mem` is refused), so the timing was checked on a scope
(2026-10-20: 8 µs pulse 420 µs after the trigger, as set, with the laser duty at 0). Each frame's description records
`laser_duty_pct`, `laser_pulse_us`, `laser_offset_us`, `exposure_us` and `gain`. The default offset places a pulse in the middle of the camera's exposure window at the
minimum exposure (measured; see below).

Bench measurements of the camera's exposure window (2026-10-20, the laser pulse as the probe, camera in its trigger mode): with the exposure set
to 5 ms the window starts about 1.3 ms after the trigger's rising edge and lasts about 8 ms, and with 20 ms it lasts about 30 to 44 ms, so
the exposure the camera uses is about 1.7 times the value set (the control is not in true 100 µs units). At the minimum setting (100) a fine scan
(25 µs steps, 100 µs pulse) shows the window from about 1.25 ms to 1.45 ms after the trigger, about 200 µs long. Its start is steady: over 260 frames
at 5 Hz with the pulse on the rising edge, the spread of the brightness beyond the laser's own noise (measured on the plateau) corresponds to at most
0.8 µs rms of timing jitter, with no drift above 0.3 % over about a minute. A 3 to 5 µs pulse therefore sits in the middle of the window, at the default
offset of 1350 µs, with about ±90 µs of margin. The window may shift with temperature or camera state and has not been checked over a longer time or
across temperature. Two tools in `canary/tools/` were used: `laser_timing_scan.py` sweeps the laser offset and records the frame brightness at
each step (every step power-cycles the camera, about 25 s, because the camera does not resume after the triggers are restarted under it;
`--exposure-sweep` instead steps the exposure with the laser off), and `aim_helper.py` prints the position and size of the laser spot from the
newest frame of a running acquisition. Room light changes distort frame-mean comparisons, so measure in a light-tight box. `laser_sweeps.py` runs short acquisitions over camera gain, laser pulse width and laser current and reports the spot signal, the background and the
noise for each (about 25 s per setting); results are in `hardware/electronics/laser-driver/README.md`.

### Preview

The Preview page (`/preview`, issue #40) reconstructs one plane of a hologram at a time, on request, for
checking the optical path and looking through recorded data before it is downloaded: the latest captured
image, or any frame of a recorded run, a depth slider, zoom and pan (wheel, buttons or two-finger pinch),
contrast (auto with a clip, or locked across planes), gamma, dark-on-light shading, a grid, a scale bar and
"save view", which saves exactly the view on screen. It is a preview, not a measurement: the values are
relative (the hologram is divided by its own mean brightness), the depth step is up to the user, and
standardised processing is done with PyOPIA after download. `web/reconstruct.py` holds the reconstruction
(angular spectrum, float32, real-input FFTs, tested against a direct implementation; no instrument imports) and `web/preview.py` the instrument's service around it (sources, caches, requests); the page is
`web/static/preview.{html,js,css}`. `preview.js` is the viewer core (recorded runs only) and `preview-live.js` is
the instrument-only part (the live camera, recording, auto save, the laser confirmation), which fills in the core's
extension points (`ext`); the core, the viewer's markup (between the `viewer:begin` and `viewer:end` comments in
`preview.html`, leaving out the elements marked `data-instrument-only`), `reconstruct.py` and `png.py` are what the
CANARY-explorer repository copies.
The reconstruction settings include a zero-order notch (`zero_width`, `zero_keep`): by default only the spectrum's first row and column are zeroed, as PyOPIA does; with a width above 0 the spectrum is instead reduced round zero frequency on a raised-cosine slope of that many bins, keeping the given fraction (0 to 1) at zero frequency. It removes the smear that a large object with a sharp-edged profile leaves along the image's vertical or horizontal; wide notches also hollow the object (tried on a large animal: width 4 to 10 with 0.3 to 0.5 kept looked best).

A stored frame can be corrected by a background made from frames of its own run before it is reconstructed (a background from another
run does not fit: what sticks to the windows differs from run to run). The page's "Background" choice is none, fixed (default: 10 frames
spread evenly over the run) or local (the 10 frames nearest the one shown, as many before as after it, so it follows changes within the
run; slower), each the middle value of every pixel; `bgmode`, `bgn` and `bgstat` in the request. The page shows the frame count and any
difference in exposure, laser or gain settings between the background's frames, or from the frame shown. The raw view is corrected too, with the
background's mean level put back so that it keeps the camera's grey range (a saturated pixel is still marked).

**Live camera (bench test).** The Preview page's image source "Live camera" runs the camera while the page is open
(about 3.5 s to start, 5 frames a second from the PRU firmware, the page showing about two a second) and shows the
latest frame as the raw image or reconstructed at the slider depth, with a recorded background subtracted from it first
(when there is one). "Record background" takes 10 frames, one every 2 s, then stops and shows summary statistics: the mean
level and its range, the saturated and dark fractions, the noise per pixel and of the average, and how much the
brightness changed while it was recorded, with a verdict (stable, changing, saturated, dark; the thresholds are
starting values in `web/live.py`). Only one connection can run the camera: it holds the camera lock, so captures and
acquisitions are refused meanwhile, other connections are returned to the Status page, and the session ends when the
owner stops it, closes the page (30 s), on a camera fault, on a low battery, or when the web
service stops (the camera supply and triggers are switched off first). The camera runs at the shortest exposure (100 µs).
Starting it asks for a confirmation, because it switches the laser on: the saved current and pulse width (the Config page's "Laser and camera"
section; 60 % and 0.2 µs unless changed; a current of 0 means no laser and no confirmation), 5 pulses a second, in step with the frames (the same firmware patching as the acquisition); stopping the session for any reason sets
the current to zero and parks the trigger firmware first, as the laser safe state above. The request is `POST /api/preview/live/start` with
`"laser": true`; without that field the laser stays off.
"Record images" writes every frame the live camera delivers (5 a second, about 1 MB each) to a new run in the data store, named by
its start time, with the acquisition's metadata trailer (sequence, time, rate, laser, exposure and gain, pressure and temperature
read once a second, the system ID and the auxiliary data; `source=live_record`) and an `events.log`, so the run is listed on the Data page,
can be chosen as an image source and is processed like a sampling run. It stops when the owner presses the button again, when the
session ends for any reason, when the free space reaches the reserve (the session carries on) or when a write fails. The request is
`POST /api/preview/live/record` with `"action": "start"` or `"stop"`.

It needs numpy and scipy, which are not in the board's image. The web server imports them only when the
preview is first used, from the system or from `~/canary-pylib`, so the rest of the web interface works
without them, and the preview page says why it is not available. Install them from the development machine
(needs internet there, and the board's Python 3.13 on aarch64):

```bash
src/scripts/install-preview-deps.sh      # downloads the pinned wheels, unpacks them to ~/canary-pylib on the board
```

Importing them costs about 56 MB of the board's RAM for as long as the web service runs, and a hologram being
processed another 100 to 130 MB; those are released after three minutes without a request. The preview is
refused (HTTP 409) while the camera is in use, so it never competes with an acquisition. Its starting
settings (pixel size 3 µm for the OV9281, wavelength 660 nm, refractive index 1.33, offset 0 mm) can be set with
`--preview-pixel-um`, `--preview-wavelength-nm`, `--preview-n` and `--preview-offset-mm` on `web/server.py`,
and each browser keeps its own changes. **The offset (the air-equivalent distance from the sensor to the front
of the sample volume) is a placeholder until it is measured**; the wavelength is the laser's as drawn in
`docs/diagrams/power-usb-architecture.drawio`. The line under the image shows the run's auxiliary data and, for a stored frame, the
external temperature and pressure recorded with it (the `X-Temperature-C` and `X-Pressure-Dbar` headers of `plane.png`; nothing is shown
for a frame without a value, or for the live camera).

### Sampling

The Status page starts and stops sampling at the rate set on the Config page, 5, 1, 0.5 or 0.1 Hz (issue #31), and shows
how long the free space lasts. It runs `canary/acquisition.py --rate N` as a systemd service (`canary-acquisition@N`,
`acquisition/canary-acquisition@.service`, installed by `acquisition/install.sh` and not enabled at boot) that survives a
restart of the web interface and stops cleanly on SIGTERM; a polkit rule in `web/49-canary-services.rules` lets the canary
user start and stop only those four instances. A run started by hand shows as running but is stopped where it was started.
Each frame records its rate (`rate_hz` in the metadata).

The PRU trigger period is a compile-time constant, so there is one firmware per trigger rate (`pru/camera_trigger/Makefile`:
`camera_trigger.out` at 5 Hz, `camera_trigger_1hz.out`, `camera_trigger_0p5hz.out`), chosen by `canary/hardware.py` from the rate.
**The camera delivers no frames once its trigger period passes about 5 s** (bench test 2026-10-16: 5 s works; 6, 7, 7.5 and
10 s give none), so 0.1 Hz is every fifth frame of the 0.5 Hz trigger (`--keep-every`). Frame intervals measured on the board
over a run at each rate: 5 Hz mean 0.1997 s (sd 4 ms), 1 Hz 0.9999 s (sd 6 ms), 0.5 Hz 1.9992 s (sd 4 ms), 0.1 Hz 9.996 s.

### Collimation

The Collimate page (`/collimate`, from the Collimation card on the Config page; `web/collimate.py`, `collimation.py`) checks and sets the
focus of the collimator. It needs the flange trough with its two-slit target and flange wedges
([printed bench tools](../hardware/mechanical/exports/print/README.md)): the laser flange in groove 0 and the camera flange in the
groove chosen on the page, both without their windows and tubes. For each target groove, start the live preview, align the slits to the
two marked lines and press Measure: 20 frames are averaged and the slit pattern fitted (under a minute on the board). Two or more
positions give how far the fibre is from the focus and how many turns of the collimator's screws to apply (0.5 mm a turn; clockwise
moves the fibre towards the lens). After turning them, measure the far position again until the result reads collimated. A report can
be saved and opened again. The limits for "collimated" and the fit-quality thresholds are starting values.

### Offset

The Offset page (`/offset`, `web/offset.py`; reached from the Offset card on the Config page, under the Collimation card) measures the reconstruction offset: the air-equivalent distance
from the sensor to the front of the sample volume, which is the outside face of the camera window. It needs the 50 mm spine (the path length setting must be at least 40 mm), the volume in air, the
instrument collimated and the offset target (`hardware/mechanical/parts/test-jigs/offset_target.py`: the collimation's two-slit target made to lie flat on a window). The target is held on the camera window
and then on the laser window, with its flush (slit) side towards the camera at both (it is not turned over between them: on the laser window its recessed side is on the window and the membrane is 3.0 mm in front of it); each position averages the frames of a live preview with the laser on (the collimation page's preview and capture) and takes the row-averaged slit profile. The two
patterns are fitted together for the one distance (`tools/slit_fresnel.py fit_offset()` in its own process, `web/offset_fit.py`, about a minute on the board): the laser-window position is the path length less the target's 3.0 mm thickness further
from the sensor than the camera-window position, the slits' centres and widths are fitted at each trial offset from 4 to 24 mm, and the offset is where the summed residual is least. Neither the printed pitch nor
the slit widths need be known. The pattern close to the sensor hardly depends on distance, so the far position carries most of the information. The fringes fix a distance only up to pixel^2 / wavelength, so the
error includes an allowance of 2 % of the far distance (`SCALE_TOL`) for the pixel size and wavelength. Both previews (Collimate and Offset) show the camera's grey levels as recorded (2 x 2 averages, no contrast stretch) with the 1st and 99.7th percentile levels in the caption. After each position the page judges the
exposure from the profile (starting values, `CONTRAST_GOOD` 40 and `LEVEL_HIGH` 230 in `offset.py`, from the first measurement with the target, whose pattern varied by about 100 grey levels and fitted to 3 to 4 %): too bright
(95th percentile above 230, or more than 1 % saturated), dim (the pattern varies by less than 40 grey levels) or good, with the settings to try. The pulse width is what freezes the particles, so it is kept short: more light comes from the laser current first (up to the 60 % ceiling) and from a longer pulse only then; less light comes from a shorter pulse first and from a lower current (not below 25 %) only when the pulse is already at its 0.04 us minimum; a measurement that is good at a low current is told the same brightness is available from full current and a shorter pulse. The change in brightness is taken as proportional to the pulse width and to the current (the laser's threshold makes a current change act a little more strongly), so the advice is a first step: measure again. Each position of a report records the laser current, pulse width and gain in force, and the advice is stored with a version number; when a saved report is opened, the page works the advice (and the "does not match the fit well" warnings) out again from the stored profiles and settings if the report has none or an older version (`offset.js` repeats the rules of `exposure_advice()`, with the numbers served by `/api/offset/info`; the file is not changed), and says so; a report made before the settings were recorded gets its verdict without settings to try. "Use this offset" saves it in the settings file (`offset` key, with its error and date; `auxdata.save_offset`) and a report
in `/var/lib/canary/collimation` (`offset_*.json`). From the next start of sampling every frame carries `offset_mm=`, the Status page shows it in the Sampling panel, and the Preview page uses it as its offset
for a run's frames and for the live camera.

### Sampling at boot

The Config page's Sampling at boot section turns on sampling that starts by itself after a boot, at one of the four rates
(`POST /api/autostart`, `{"enabled": true, "rate_hz": 1}`; saved in `/var/lib/canary/settings.json`, off by default). The web
service starts it 10 s after the web service itself starts (`AUTOSTART_DELAY_S` in `canary/web/app.py`), by the same route as
the Sampling card, so each boot makes a new run and a magnet shutdown stops it cleanly. The setting is read again when the 10 s
are up, so turning it off in between cancels the start. A restart of the web service (deploy.sh) does not start sampling again
(a marker in `/dev/shm`, which a reboot clears). It is not started below the low-battery warning level (3.6 V), or if the camera is
in use or the service is missing; the Config page then says why. The Status page reports the state (`autostart` in the status).

The camera LED (usr2) is the sign that the instrument is ready: it blinks slowly from the start of the status LED program until
sampling has started and the camera is running, then glows steadily (2 Hz or faster) or flashes once per frame (slower rates).
With `DARK_WHILE_SAMPLING=1` (see Status LEDs) it goes dark instead, so that setting should not be used together with sampling
at boot if the LED is to be the ready signal.

### Status LEDs

`canary/leds.py` (service `canary-leds`, installed by `leds/install.sh`) drives the user LEDs as status lights (issue #35):
usr1 stays the kernel heartbeat; usr2 shows the camera (solid when sampling at 2 Hz or faster, a flash per frame when slower,
a slow blink when the camera is in use for something else); usr3 the WiFi access point (solid up, fast blink with a client);
usr4 warnings (slow blink: low battery; fast blink: a fault, including a crashed PMIC interrupt thread; solid: shutting down).
The scheme is a first proposal in one function (`patterns`), and `DARK_WHILE_SAMPLING=1` in `/etc/canary/leds.conf` keeps
usr2 to usr4 off while sampling. It needs no root; `python3 leds.py --once` prints the current patterns and `--demo` shows them.

### PMIC interrupt thread (issue #39)

The kernel's TPS65219 driver can crash the PMIC's interrupt thread, after which the reed switch and power button are not
delivered. The status page shows "Reed switch: not working on this boot", the warning LED blinks fast, and the boot log
records `pmic_irq_thread=ok|dead|NA`; shutting down from the page still works.

### WiFi transmit power

`TXPOWER_DBM` in `/etc/canary/wifi.conf` (a whole number 0 to 20, default 10) limits the access point's transmit power. The WiFi dongle is
powered from the dock's wireless receiver, which it shares with the board and the battery charger, and a dongle on the dock supply failed twice
under sustained transmitting while the cell was charging, so the power is kept to what the link needs (a 0 dBm limit still gave a 54 Mb/s link
a few metres away). `canary-ap` applies it at every start, before `hostapd`, through the kernel's SAR limit (`iw phy <phy> set sar_specs 0 0:<4 x dBm>`),
which the `rtw88` driver honours (it accepts `iw set txpower` without acting on it); drivers without SAR support get `iw dev wlan0 set txpower`
instead. The out-of-tree driver of the RTL8188EUS dongle is of that kind and also accepts it without acting on it: with that dongle the limit has no
effect (the signal received by a client did not change between 20, 10 and 0 dBm), and `canary-ap` logs that the power was requested, not that it was set. A dongle that is re-plugged or restarted loses the limit, and the service applies it again when the dongle reappears. If neither command
works the driver's default power stays and `canary-ap` logs a warning; the access point still starts. The applied index can be read in
`/sys/kernel/debug/ieee80211/<phy>/rtw88/tx_pwr_tbl` (root).

### WiFi settings

The Config page's WiFi settings section changes the network name and/or the passphrase (blank fields keep the current
values). The name must be 1 to 32 and the passphrase 8 to 63 printable ASCII characters, and the passphrase is typed twice;
the page and `POST /api/wifi` (needs the `X-CANARY` header) both check this. `/etc/canary/wifi.conf` holds the passphrase and
is readable by root only, so the web service (user `canary`) cannot write it. It writes a request file,
`/var/lib/canary-wifi/request.json` (mode 0600), and starts `canary-wifi-apply.service` (allowed by the polkit rule in
`src/web/49-canary-services.rules`). That runs `src/wifi/canary-wifi-apply` as root, which treats the request as
untrusted (a regular file of at most 1024 bytes, owned by `canary`, values checked again), changes only the `SSID` and
`PASSPHRASE` lines of `wifi.conf` (keeping the other settings and mode 0600), deletes the request and, 2 s later so the
page's answer is delivered, restarts `canary-ap.service`. Every device is disconnected and has to join again with the
new settings. A passphrase that is lost cannot be recovered from the page; it is in `wifi.conf` (and on the serial
console). The passphrase is not written to the log. The section appears as usable only where `src/wifi/install.sh` has
set up the helper. Tests: `tests/test_wifi_apply.py` (the helper, with its paths and restart overridden by environment
variables) and `tests/test_web.py`.

### Shutdown

The Config page's Power section shuts the instrument down: "Shut down instrument…", a warning of what it does
(the WiFi goes away and only a magnet tap on the reed switch wakes it), and a field in which the word `shutdown`
must be typed before "Shut down now" is enabled. `POST /api/shutdown` needs the `X-CANARY` header and the same word,
and the server checks both. It stops the live camera cleanly (camera supply and triggers off), then runs
`systemctl poweroff` 1.5 s later so the answer reaches the page; an acquisition that is running is stopped by the
shutdown itself (it handles SIGTERM). The page shows the section only as usable when the login manager would
power the board off for the `canary` user (`busctl ... CanPowerOff`, from the polkit rule `src/power/49-canary-power.rules`,
installed by `src/power/install.sh`); otherwise it says it is not set up. Nothing on the page can undo a shutdown.

### Image trim

Provisioning removes what the instrument does not use from the stock image (issue #38). `system/trim.sh` (run by
`system/install.sh`; `DRY_RUN=1 ./trim.sh` shows what it would do without root, and `untrim.sh` undoes it) caps the journal at
200 MB, turns LLMNR off, disables unused services and timers (among them Cockpit, gpsd, Bluetooth, unattended upgrades and the
firewall), skips the USB gadget services in the WiFi boot entry and makes multi-user the default target. `system/tidy-boot.py`
leaves only the two CANARY boot entries, and `system/purge-packages.sh` uninstalls the packages listed in
`system/packages-purge.txt`.

## Data store and downloads

Each acquisition run is a directory of frames and an `events.log` under the data
store, `/srv/canary/data`, which is separate from the canary user's home (created by
`data/install.sh`; `acquisition.py` falls back to `~/canary-data` on a board without it).
Run directories are named by their UTC start time. Everything on the instrument is UTC.

Data is fetched over WiFi, two ways:

- **The web page** has a Data section listing the runs, with a zip per run (runs over
  2000 frames come in parts of 2000). The zip is built and compressed (Deflate level 1)
  as it is sent: nothing is compressed on the card, so frames stay plain TIFFs. On the
  board a 40-frame run (41 MB) took 11 s to download, about 3.7 MB/s of frames, which is
  about the speed of the link, so compression does not slow it. Lossless compression gains
  little on holograms (about 1.2-1.5x on sample holograms, to be confirmed on CANARY's own),
  so it saves roughly 15-30% of the bytes sent, not more. Single files are at
  `/files/<run>/<name>` with Range support. Downloads answer 409 while the camera is in
  use, so reading the card cannot cost frames. Only `frame_*.tiff` and `events.log`
  are ever listed or served, and symbolic links never are. Each run has a **Delete** button
  with a confirmation (`DELETE /api/runs/<run>`): it removes only frames and the events log, refuses
  a folder holding anything else, and is refused while the camera is in use. Each deletion is logged
  with the client's address, passed on by nginx in `X-Forwarded-For` (trusted only from this machine).
- **Demo data**: `data/demo/` holds two example runs of one frame each (the whisker of a cat in the sample volume, in focus at 7.25 and 47.0 mm
  into it), recorded with this instrument; `data/install.sh` copies them into the store the first time it runs, so a freshly provisioned board has
  holograms to open on the Preview page. A demo run that is deleted is not put back, unless the installer is run with `CANARY_DEMO_REINSTALL=1`. Their licence is in `data/demo/README.md`.
- **SFTP**, for bulk transfers: the account `canary-data`, which has no shell, is read-only
  and sees only `/srv/canary` (the data is in `/data`). `data/install.sh` creates it and sets its
  password to a documented default, the same as the WiFi default, because the data is not
  confidential; set `CANARY_DATA_PASSWORD` when first running the installer to use another.
  `rsync` and `scp` over SSH as the canary user also work.

**Frame integrity.** Each frame carries its own metadata and SHA-256 in the TIFF
`ImageDescription` tag, so a file stays checkable wherever it is copied:
`seq=..;unix_ts=..;rate_hz=..;pixel_um=..;laser_duty_pct=..;laser_pulse_us=..;laser_offset_us=..;exposure_us=..;gain=..;pressure_dbar=..;temperature_c=..;sensor_age_s=..;system_id=..;orientation=rot180;sha256=<hex>`
(time, rate, the sensor's pixel pitch in micrometres, laser and camera settings, pressure, temperature and the system ID, `NA` where unavailable). From a run started after 2026-11-15 the image information set on the Config page is also in it: `refractive_index=` (of the sample medium: 1.00 for air, 1.33 for water), `path_length_mm=` (the distance between the window faces: the gap of the spine fitted, 50, 25 or 12.5 mm, chosen on the Config page; it and the index are also shown in the Status page's Sampling panel), and `station_id=` and `note=` when set; the Preview page takes the refractive index from the frames of a run, the path length as the deepest plane (its depth slider's maximum), and the offset as its offset setting (`offset_mm=`, present once measured: see Offset). The TIFF
resolution tags carry the same pixel pitch (pixels per centimetre); a captured PNG has it in a `pHYs` chunk and in its text. Files
recorded before this was added have no `pixel_um` and their resolution tags say 72 per inch, which is not the sensor's. The hash covers the pixels followed by the text
before `;sha256=`, so damage to any of them is detected. Baseline TIFF has no checksum of its own and readers ignore the
extra text. `canary/tools/verify_frames.py` (standard library only) checks run folders, downloaded zips and single files, and
reports gaps in the sequence numbers:

```
python3 canary/tools/verify_frames.py [-v] <run folder | run.zip | frame.tiff> ...
```
## Discharge test

`canary/tools/discharge_test.py LOG.csv` runs the acquisition loop (camera streaming, frames discarded) on battery and logs a CSV row every 10 s: battery
voltage (mean, minimum and maximum of one reading per second), dock-sense counts, the temperature and pressure sensors, frame count and rate, SoC temperature
and load. Every 20 minutes (`--cpu-steps`) the load alternates between the camera alone and the camera plus one busy loop per core, so the voltage step
between the phases gives the loaded resistance of the cell through the discharge. A watchdog stops the run, makes the laser path safe and powers the board
off when the temperature reaches 45 C, rises 5 C above its baseline or 3 C within 10 minutes, cannot be read for 90 s, or the battery falls below 3250 mV
(a backstop to the low-battery monitor). The run refuses to start while the board is docked (`--allow-docked` overrides). Each line is synced, a `# end` line
closes a finished run, and a log whose last line is not `# end` ended without a stop (power lost), which the next start records. Run it from a serial
console or a detached session, since WiFi does not work on battery alone.

## Storage guard

A frame is an uncompressed TIFF of about 0.92 MB, so 5 Hz fills the card at about
4.6 MB/s (17 GB an hour). `canary/acquisition.py` keeps a reserve of free space for the
rest of the system (logs, the journal, deploys): `--min-free-mb`, default 1024. It does
not start when less than one frame fits above the reserve, and it stops cleanly one
check (2 s of frames) before the free space would go below it, with exit status 5 and a
`storage:` line in `events.log`. A write that fails with "no space left on device" ends
the run the same way. The check uses the size of the frames actually written.

The web page shows what the free space holds: the number of images and the run time at
the selected sampling rate. While acquiring it shows the run's own figures and the time
left. The arithmetic is in `canary/storage.py`, shared by the guard and the page.

## System identity

Each unit has a system ID: `canary-` plus the 12 hex digits of the WiFi
dongle's MAC address, in lower case (for example `canary-98038e9f22e5`), kept
in `/etc/canary/system-id`. `system/canary-identity` creates it the first
time the dongle appears (or during provisioning, if the dongle is attached)
and never recomputes it, so replacing the dongle does not change it. The
acquisition loop writes it into every frame's metadata as `system_id`, or `NA`
with a logged warning if the file is missing.

The hostname is `canary-` plus the last four digits of the ID (for example
`canary-22e5`), the same suffix as the WiFi network name.

Clients reach the unit by name, `canary-22e5.local` (with its own suffix),
with the IP address, 192.168.4.1, as the fallback. The name resolved from a
Linux laptop, an iPhone, a Mac and a Windows 11 Pro machine (first time, after
a reboot; an earlier failure on that machine was not explained). It did not
resolve from an Android phone (Chrome), where only the IP address works
(2026-10-07).

## Boot log

`canary-bootlog.service` (installed by `system/install.sh`, running `canary/bootlog.py`) appends one record
per boot to `/var/lib/canary/boot.log`, and a `--- clean shutdown` marker when the board is shut down in an orderly
way. A boot record not followed by that marker was not shut down cleanly (power loss, brown-out, hang, force-off);
the next record says so in `previous_shutdown`. A record holds:

- the PMIC (TPS65219): `POWER_UP_STATUS_REG` decoded (power-up source, state, retry count; after two failed
  power-up retries it stays in INITIALIZE until VSYS is power-cycled, which would show as `retry=3`), the fault
  flags (`pmic_faults`, with the raw registers 0x2B-0x33) and two configuration registers. The reads clear nothing.
  The kernel driver handles the PMIC interrupt earlier in the boot and may already have cleared fault flags.
- the DS3231 oscillator-stop flag and temperature (its own die on the PCB underside, so it follows the board and not the air; equal to the room at a cold boot),
  the battery voltage from the ADC, the SoC thermal zones, the USB devices present (the camera and the WiFi
  dongle), free space, and counts of kernel Oops/WARNING lines and ext4 journal recoveries.

An item that cannot be read is recorded as `unreadable (...)`. `python3 canary/bootlog.py --print` shows a record
without writing the file. The log is trimmed to about 100 kB when it passes 200 kB.

## Base image

Debian 13.3 (trixie), kernel `6.12.57-ti-arm64-r58`. Pinned image, checksum,
and toolchain versions: see
[issue #8](https://github.com/nimmo-smith-technologies/CANARY/issues/8).
