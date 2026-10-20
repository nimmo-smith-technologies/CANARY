/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * Bench test for the laser safe state: drives the PLUS output (P2.02, PRU0 GPO bit 8, muxed by overlays/canary-laser-trig)
 * high and keeps it there. Used to see what the pin does when the PRU is stopped while the output is high (a stuck PLUS
 * is the case the laser driver's other layers - boost off, current-set PWM at zero - must cover). Run it with the
 * camera boost off and the PWM at zero:
 *     load it with pru/load.sh (or by writing remoteproc1 as the canary user), watch P2.02, then
 *     python3 canary/hardware.py pru stop
 */
#include <stdint.h>

volatile register uint32_t __R30;

#define LASER_TTL_BIT (1u << 8)

void main(void)
{
	__R30 |= LASER_TTL_BIT;
	while (1) {
	}
}
