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

**Scripted use.** `src/scripts/serial_console.py` runs one command on the
board over this connection and prints its output, and copies a file to the
board with each chunk's length checked, so it works when the network is
down or the board has no access point:

```bash
src/scripts/serial_console.py 'uname -r'
src/scripts/serial_console.py --push LOCAL_FILE /home/canary/REMOTE_FILE
```

Only one program can hold the port, so close `screen` first. The script
waits for a quiet console before sending anything and stops at a U-Boot or
login prompt. It needs only the Python standard library.

To leave `screen`, press `Ctrl-A` then `\`.

Keys pressed in the first seconds after power-up stop U-Boot at its `=>`
prompt. Type `boot` to continue.

## Console unresponsive after power-up

In testing, input sent to the serial console in the first minute after
power-up has left `systemd` unresponsive: the console stays dead and a tap
on P2.12 does not power the board off. To recover, hold P2.12 to GND for
about 9 s to force the power off, then tap it for about 1 s to boot.

Wait about a minute after power-up before typing on the console. Whether
these stalls have the same cause as the one below has not been tested.

## Reboot or shutdown stalls until a terminal opens the serial port

A reboot or shutdown can stall for minutes, with the heartbeat LEDs still
running and no network, and carry on as soon as a terminal opens the serial
port. Bench observations:

- The debug UART's tty honours software flow control (`ixon`). After an XOFF
  byte (0x13) was sent to a running board, an 8 KB write to `ttyS2` blocked,
  and a reboot then did not begin (the network stayed up for 270 s) until an
  XON byte (0x11) was sent, which released it within 2 s. Opening the port
  alone did not release it. That `systemd` is blocked writing its status
  messages to the console is inferred, not observed directly.
- With a long uptime and the port closed, two reboots stalled for 291 s and
  155 s (reboot command to the journal stopping), ending when a terminal
  opened the port. Two reboots after uptimes of 2 and 3.5 minutes (one with
  the port opened briefly beforehand) did not stall. What first sends the
  XOFF in the unattended cases has not been established.

`console/install.sh` installs `/etc/profile.d/canary-console-noflow.sh`, which
turns off `ixon` and `ixoff` on `ttyS2` in the autologin shell, from about 15 s
after power-up. With them off, the same XOFF, 8 KB write and reboot
completed in 5–6 s.

To release a stalled board by hand, open the port: this ended the stalls
that occurred unattended. If that does not release it, send an XON byte
(0x11).

## Serial console text arrives late

Text the board prints while the port is closed can arrive in a burst when the
port is next opened. Timestamps taken at read time are not the time of the
event; use the board's own timestamps (the `[seconds]` prefix on kernel and
`systemd` messages, or the journal).
