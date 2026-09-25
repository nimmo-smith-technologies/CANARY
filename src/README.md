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
ssh canary@192.168.7.2
```

Override the target: `CANARY_BOARD=canary@<address> src/scripts/deploy.sh`.

## Base image

Debian 13.3 (trixie), kernel `6.12.57-ti-arm64-r58`. Pinned image, checksum,
and toolchain versions: see
[issue #8](https://github.com/nimmo-smith-technologies/CANARY/issues/8).
