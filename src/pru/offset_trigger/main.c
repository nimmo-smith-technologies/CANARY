/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
 *
 * PRU0 combined offset-trigger (issue #12): fires the camera FSIN pulse
 * (P1.34, PRU0 GPO bit 1), then after a precise delay fires the laser TTL
 * pulse (P1.19, PRU0 GPO bit 0) — both from the same core's timebase, so
 * the relative offset between them is deterministic.
 *
 * OFFSET_NS is measured rising-edge to rising-edge (camera pulse start to
 * laser pulse start), not end-to-start — the natural thing to set scope
 * cursors against. Retune it here and reload to test different values;
 * this isn't a calibrated optical setting yet, just a testable starting
 * point for verifying the PRU can hit a precise, controllable delay.
 *
 * Iteration counts use the same calibrated 40ns/iteration constant
 * measured in issue #11 (src/pru/laser_trigger/) for this loop shape.
 */
#include <stdint.h>

volatile register uint32_t __R30;

#define LASER_BIT  (1u << 0)
#define CAMERA_BIT (1u << 1)

#define NS_PER_ITERATION 40u

#define CAMERA_PULSE_NS 10000u   /* ~10us: Arducam FSIN minimum is 2us, margin */
#define LASER_PULSE_NS  30000u   /* ~30us: AIKE module's minimum clean pulse */
#define OFFSET_NS       500000u  /* ~500us: camera rising edge -> laser rising edge */
#define PERIOD_NS       100000000u /* ~100ms, ~10Hz */

#define CAMERA_PULSE_ITERATIONS (CAMERA_PULSE_NS / NS_PER_ITERATION)
#define LASER_PULSE_ITERATIONS  (LASER_PULSE_NS / NS_PER_ITERATION)
#define OFFSET_ITERATIONS       (OFFSET_NS / NS_PER_ITERATION)
#define PERIOD_ITERATIONS       (PERIOD_NS / NS_PER_ITERATION)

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
		/* t=0: camera FSIN rising edge */
		__R30 |= CAMERA_BIT;
		delay_iterations(CAMERA_PULSE_ITERATIONS);
		__R30 &= ~CAMERA_BIT;

		/* wait until t=OFFSET_NS (measured from the camera rising edge) */
		delay_iterations(OFFSET_ITERATIONS - CAMERA_PULSE_ITERATIONS);

		/* t=OFFSET_NS: laser TTL rising edge */
		__R30 |= LASER_BIT;
		delay_iterations(LASER_PULSE_ITERATIONS);
		__R30 &= ~LASER_BIT;

		/* wait out the rest of the period */
		delay_iterations(PERIOD_ITERATIONS - OFFSET_ITERATIONS - LASER_PULSE_ITERATIONS);
	}
}
