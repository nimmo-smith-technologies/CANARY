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
 *
 * It also pulses the laser driver's PLUS input (P2.02, PRU0 GPO bit 8) once per frame, LASER_OFFSET_NS after the FSIN
 * rising edge and LASER_PULSE_NS wide. The laser only emits if the camera boost is on and the current-set PWM (P1.36)
 * is above zero (hardware.py), so with the PWM at zero the pulses do nothing. The offset is a starting value, not yet
 * matched to the camera's exposure window. Both can be changed without rebuilding: they are the values in `laser_params`
 * below, which hardware.py patches into a copy of the firmware image (found by the two marker words) before loading it
 * (the Makefile can also override the defaults with -D). The firmware keeps the values inside safe limits whatever it is
 * given: the pulse is at most 100 us wide and ends well before the next trigger.
 */
#include <stdint.h>

volatile register uint32_t __R30;

#define CAMERA_FSIN_BIT (1u << 9)
#define LASER_PLUS_BIT  (1u << 8)

#define NS_PER_ITERATION 40u

#define PULSE_HIGH_ITERATIONS   (10000u / NS_PER_ITERATION)    /* ~10us */
#ifndef LASER_OFFSET_NS
#define LASER_OFFSET_NS 1350000u /* FSIN rising edge to PLUS rising edge, ~1350us: the middle of the camera's exposure window (about 1.25 to 1.45 ms at the minimum exposure) */
#endif
#ifndef LASER_PULSE_NS
#define LASER_PULSE_NS  5000u   /* PLUS width, ~5us (the driver's design pulse) */
#endif
#define LASER_OFFSET_ITERATIONS (LASER_OFFSET_NS / NS_PER_ITERATION)
#define LASER_PULSE_ITERATIONS  (LASER_PULSE_NS / NS_PER_ITERATION)
#define LASER_PULSE_MAX_ITERATIONS (100000u / NS_PER_ITERATION) /* never wider than 100us */
#define LASER_GUARD_ITERATIONS     (10000u / NS_PER_ITERATION)  /* PLUS ends at least 10us before the next trigger */
/* The laser timing in loop iterations, between two marker words; see hardware.py patch_laser_timing(). */
#define PARAMS_MARKER_A 0x4C415331u
#define PARAMS_MARKER_B 0x31534C41u
volatile uint32_t laser_params[4] = {PARAMS_MARKER_A, LASER_OFFSET_ITERATIONS, LASER_PULSE_ITERATIONS, PARAMS_MARKER_B};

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
	uint32_t offset, pulse;

	while (1) {
		offset = laser_params[1];
		pulse = laser_params[2];
		/* anything outside the limits falls back to the defaults */
		if (offset <= PULSE_HIGH_ITERATIONS || pulse > LASER_PULSE_MAX_ITERATIONS ||
		    offset + pulse + LASER_GUARD_ITERATIONS >= PULSE_PERIOD_ITERATIONS) {
			offset = LASER_OFFSET_ITERATIONS;
			pulse = LASER_PULSE_ITERATIONS;
		}

		__R30 |= CAMERA_FSIN_BIT;
		delay_iterations(PULSE_HIGH_ITERATIONS);

		__R30 &= ~CAMERA_FSIN_BIT;
		delay_iterations(offset - PULSE_HIGH_ITERATIONS);

		__R30 |= LASER_PLUS_BIT;
		delay_iterations(pulse);
		__R30 &= ~LASER_PLUS_BIT;
		delay_iterations(PULSE_PERIOD_ITERATIONS - offset - pulse);
	}
}
