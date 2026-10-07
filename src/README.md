<!--
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# CANARY firmware and processing software

Processing software and PocketBeagle 2 firmware for CANARY, licensed
GPL-3.0-or-later (see [../LICENSING.md](../LICENSING.md)).

## Layout

- `pru/` — PRU firmware
- `canary/` — application code running on the A53 cores (mode state
  machine, acquisition loop, web interface)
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

On a freshly-flashed board, after deploying, run once on the board:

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
system ID and hostname service).
It is safe to re-run.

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

## Base image

Debian 13.3 (trixie), kernel `6.12.57-ti-arm64-r58`. Pinned image, checksum,
and toolchain versions: see
[issue #8](https://github.com/nimmo-smith-technologies/CANARY/issues/8).
