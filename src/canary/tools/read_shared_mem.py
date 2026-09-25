#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Reads the first 32-bit word of PRU shared RAM (ICSSG0 shrdram2, physical
0x30050000) once a second, to verify PRU0 firmware is running. Read-only.
Requires root (reads /dev/mem directly).
"""
import mmap
import os
import struct
import time

PHYS_ADDR = 0x30050000


def main():
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    try:
        mm = mmap.mmap(
            fd,
            mmap.PAGESIZE,
            flags=mmap.MAP_SHARED,
            prot=mmap.PROT_READ,
            offset=PHYS_ADDR,
        )
        try:
            while True:
                value = struct.unpack_from("<I", mm, 0)[0]
                print(value)
                time.sleep(1)
        finally:
            mm.close()
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
