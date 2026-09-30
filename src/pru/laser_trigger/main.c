/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * PRU0 laser TTL trigger test (issue #11): generates a repeating TTL
 * pulse on P1.19 (PRU0 GPO bit 0, muxed via overlays/canary-laser-trig)
 * for oscilloscope verification, ahead of driving the actual AIKE laser
 * module.
 *
 * Iteration counts below are calibrated against an oscilloscope
 * measurement, not assumed from the PRU0 clock rate: the volatile loop
 * variable in delay_iterations() forces a real load/compare/branch/
 * increment/store every pass, which measured out to ~40ns/iteration on
 * this board — not the ~3ns/cycle a naive 333MHz assumption would give.
 * Re-measure if this loop's code generation ever changes.
 */
#include <stdint.h>

volatile register uint32_t __R30;

#define LASER_TTL_BIT (1u << 0)

#define NS_PER_ITERATION 40u

#define PULSE_HIGH_ITERATIONS   (30000u / NS_PER_ITERATION)    /* ~30us */
#define PULSE_PERIOD_ITERATIONS (10000000u / NS_PER_ITERATION) /* ~10ms, ~100Hz */

static void delay_iterations(uint32_t iterations)
{
	volatile uint32_t i;

	for (i = 0; i < iterations; i++) {
		/* volatile: prevents -O2 eliminating this loop (see issue #9) */
	}
}

void main(void)
{
	while (1) {
		__R30 |= LASER_TTL_BIT;
		delay_iterations(PULSE_HIGH_ITERATIONS);

		__R30 &= ~LASER_TTL_BIT;
		delay_iterations(PULSE_PERIOD_ITERATIONS - PULSE_HIGH_ITERATIONS);
	}
}
