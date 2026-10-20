/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * Parking firmware for the laser safe state: clears every PRU0 output (the laser PLUS on P2.02 and the camera trigger on
 * P2.04) and idles. A PRU that is simply stopped keeps its output register as it was (bench test 2026-10-20: PLUS held high
 * stayed at 3.3 V after `remoteproc stop`, and the driver board's pull-down cannot overrule a pin that is being driven), so
 * hardware.py loads this first and then stops the PRU: the outputs stay low after the stop.
 */
#include <stdint.h>

volatile register uint32_t __R30;

void main(void)
{
	__R30 = 0;
	while (1) {
	}
}
