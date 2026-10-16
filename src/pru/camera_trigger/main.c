/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * PRU0 camera FSIN trigger test (issue #12): generates a repeating pulse
 * on P2.04 (PRU0 GPO bit 9) for oscilloscope verification, ahead of
 * driving the camera's actual F (FSIN) pin. Arducam's OV9281 trigger
 * docs specify a minimum 2us pulse width — this uses 10us for margin.
 *
 * Iteration counts use the same calibrated 40ns/iteration constant
 * measured in issue #11 (src/pru/laser_trigger/) for this same loop
 * shape/compiler flags.
 */
#include <stdint.h>

volatile register uint32_t __R30;

#define CAMERA_FSIN_BIT (1u << 9)

#define NS_PER_ITERATION 40u

#define PULSE_HIGH_ITERATIONS   (10000u / NS_PER_ITERATION)    /* ~10us */
/* One period in loop iterations; the Makefile overrides it for the slower rates (issue #31). */
#ifndef PULSE_PERIOD_ITERATIONS
#define PULSE_PERIOD_ITERATIONS (200000000u / NS_PER_ITERATION) /* ~200ms, ~5Hz */
#endif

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
		__R30 |= CAMERA_FSIN_BIT;
		delay_iterations(PULSE_HIGH_ITERATIONS);

		__R30 &= ~CAMERA_FSIN_BIT;
		delay_iterations(PULSE_PERIOD_ITERATIONS - PULSE_HIGH_ITERATIONS);
	}
}
