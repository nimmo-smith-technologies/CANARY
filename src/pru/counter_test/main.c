/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * Minimal PRU0 bring-up test: writes an incrementing counter to the start
 * of PRU shared RAM, to verify the compile/load/run toolchain end-to-end.
 */
#include <stdint.h>

#define SHARED_MEM ((volatile uint32_t *)0x00010000)

void main(void)
{
	uint32_t count = 0;
	volatile uint32_t delay;

	while (1) {
		SHARED_MEM[0] = count++;

		for (delay = 0; delay < 2000000; delay++) {
			/* volatile: prevents -O2 eliminating this no-side-effect loop */
		}
	}
}
