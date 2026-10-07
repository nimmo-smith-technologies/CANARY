<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Troubleshooting

## Talking to the board over the serial console

The serial console works with no USB or network link to the board. Use it
when the board has no USB tether (running from the battery or a bench
supply), or WiFi isn't up.

**Required:** a 3.3 V USB-TTL debug cable with a 3-pin, 1.0 mm JST-SH plug.
It fits the board's debug UART connector (J4), which carries only TX, RX and
GND. The board is powered separately. Never use a 5 V adapter.

**Open a terminal** at 115200 baud, 8N1, no flow control. On Linux:

```bash
screen /dev/ttyUSB0 115200
```

The user opening the port must be in the `dialout` group. Pressing Enter
logs in as `canary`, with no password. Boot messages appear
here too, so a board that won't start shows how far it got.

Automatic login on the debug UART is set up by the board provisioning
script, `sudo src/provision.sh`.

To leave `screen`, press `Ctrl-A` then `\`.

Keys pressed in the first seconds after power-up stop U-Boot at its `=>`
prompt. Type `boot` to continue.

## Console unresponsive after power-up

In testing, input sent to the serial console in the first minute after
power-up has left `systemd` unresponsive: the console stays dead and a tap
on P2.12 does not power the board off. To recover, hold P2.12 to GND for
about 9 s to force the power off, then tap it for about 1 s to boot.

Wait about a minute after power-up before typing on the console.

## Serial console text arrives late

Text the board prints while the port is closed can arrive in a burst when the
port is next opened. Timestamps taken at read time are not the time of the
event; use the board's own timestamps (the `[seconds]` prefix on kernel and
`systemd` messages, or the journal).
