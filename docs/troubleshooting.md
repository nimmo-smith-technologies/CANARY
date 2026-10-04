<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Troubleshooting

## Talking to the board over the serial console

The serial console works with no USB or network link to the board. Use it
when the board has no USB tether (running from the battery or a bench
supply), or WiFi isn't up.

**You need** a 3.3 V USB-TTL debug cable with a 3-pin, 1.0 mm JST-SH plug.
It fits the board's debug UART connector (J4), which carries only TX, RX and
GND. The board is powered separately. Never use a 5 V adapter.

**Open a terminal** at 115200 baud, 8N1, no flow control. On Linux:

```bash
screen /dev/ttyUSB0 115200
```

Your user needs to be in the `dialout` group to open the port. Press Enter
and you're logged in as `canary`, with no password. Boot messages appear
here too, so a board that won't start shows how far it got.

**One-time setup** (run while you still have SSH access over USB):

```bash
sudo src/console/install.sh
```

This turns on automatic login on the debug UART. It is safe because the
connector is inside the sealed housing, where physical access is already
full access.

To leave `screen`, press `Ctrl-A` then `\`.
