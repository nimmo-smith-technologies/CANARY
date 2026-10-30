#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Run commands on the PocketBeagle 2 over its debug UART, and copy files to it, without the network.

  serial_console.py 'command' [timeout_s]    run one command and print its output (default timeout 20 s)
  serial_console.py --push LOCAL REMOTE      copy a file: gzip, base64, 3500-byte chunks, each chunk's length checked
                                             and resent if wrong, whole-file sha256 printed for comparison

The port is /dev/ttyUSB0 at 115200 8N1, or the CANARY_SERIAL environment variable. The console logs in as `canary`
without a password (see docs/troubleshooting.md). Only one program can hold the port: close `screen` first.
Nothing is sent while the board may be booting: the script listens first and sends a newline only when the console has
been quiet. At a U-Boot prompt (exit 3) or a login prompt (exit 4) it reports the state and stops. A failed push (exit 5)
can leave the console with echo off; `stty echo` restores it.
"""
import base64, gzip, hashlib, os, select, sys, termios, time, uuid

dev = os.environ.get("CANARY_SERIAL", "/dev/ttyUSB0")
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd)
a[0] = 0; a[1] = 0; a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[3] = 0
a[4] = a[5] = termios.B115200
a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, a)


def drain(t):
    out = b""; end = time.time() + t
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            try: out += os.read(fd, 4096)
            except BlockingIOError: pass
    return out


def settle():
    quiet_since = None; t0 = time.time(); seen = b""
    while time.time() - t0 < 60:
        chunk = drain(0.5); seen += chunk
        if chunk: quiet_since = None
        else:
            quiet_since = quiet_since or time.time()
            if time.time() - quiet_since > 1.5: break
    tail = seen[-300:].decode(errors="replace")
    last = tail.split("\n")[-1]
    if "=>" in last or tail.rstrip().endswith("=>"):
        print("BOARD AT THE U-BOOT PROMPT (nothing sent). Type 'boot' on the console."); sys.exit(3)
    if "login:" in last:
        print("BOARD AT A LOGIN PROMPT (nothing sent)."); sys.exit(4)
    os.write(fd, b"\n"); drain(0.6)


def run(cmd, tmo):
    mark = "MK" + uuid.uuid4().hex[:6]
    os.write(fd, (cmd + "; echo " + mark + "$?\n").encode())
    buf = b""; end = time.time() + tmo
    while time.time() < end:
        buf += drain(0.3)
        if any(l.startswith(mark.encode()) for l in buf.replace(b"\r", b"").split(b"\n")):
            break
    return buf.decode(errors="replace").replace("\r", "")


if len(sys.argv) < 2 or (sys.argv[1] == "--push" and len(sys.argv) != 4):
    print(__doc__)
    sys.exit(2)

settle()
if sys.argv[1] == "--push":
    local, remote = sys.argv[2], sys.argv[3]
    raw = open(local, "rb").read()
    b64 = base64.b64encode(gzip.compress(raw, 9)).decode()
    n = 3500
    chunks = [b64[i:i + n] for i in range(0, len(b64), n)]
    run("stty -echo; rm -f %s.b64" % remote, 10)
    t0 = time.time()
    done_len = 0
    resent = 0
    for i, c in enumerate(chunks, 1):
        for attempt in range(4):
            out = run("printf %%s '%s' >> %s.b64; wc -c < %s.b64" % (c, remote, remote), 20)
            lens = [l.strip() for l in out.split("\n") if l.strip().isdigit()]
            if lens and int(lens[-1]) == done_len + len(c):
                done_len += len(c)
                break
            resent += 1
            run("truncate -s %d %s.b64" % (done_len, remote), 10)
        else:
            print("\nchunk %d failed 4 times, giving up" % i); sys.exit(5)
        print("\rchunk %d/%d (%.0f s, %d resent)" % (i, len(chunks), time.time() - t0, resent), end="", flush=True)
    print()
    out = run("base64 -d %s.b64 | gunzip > %s; rm -f %s.b64; stty echo; sha256sum %s; wc -c %s" % (remote, remote, remote, remote, remote), 30)
    print(out)
    print("local sha256:", hashlib.sha256(raw).hexdigest(), len(raw), "bytes")
else:
    print(run(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 20))
