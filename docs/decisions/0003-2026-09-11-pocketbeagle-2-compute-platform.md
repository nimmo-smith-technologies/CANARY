<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# ADR 0003 — Compute/timing platform: PocketBeagle 2

**Date:** 11 September 2026
**Status:** Accepted
**Decider:** Alex Nimmo Smith, Nimmo Smith Technologies Limited

*Note: this decision was made during initial hardware sourcing (around
June 2026), and is being formally recorded here retrospectively.*

---

## Context

CANARY's optical technique needs a precise, repeatable delay between camera
frame-sync and laser pulse onset (the offset-trigger technique) to control
effective exposure. The compute platform also needs to fit within the 2"
tube and manage instrument control, logging, and (eventually) the WiFi
configuration interface.

## Decision

Use the **PocketBeagle 2** (TI AM6254: quad Cortex-A53, dual PRU @ 333MHz,
Cortex-M4F, integrated LiPo charge management, USB-C).

## Consequences

**Positive:**
- The dual PRU cores give microsecond-precision (~3 ns/cycle) trigger
  timing directly, without a separate microcontroller such as an Arduino —
  fewer components, simpler inter-board wiring.
- Integrated LiPo charging (LM73100 + BQ21040) removes the need for a
  separate charging IC on the CANARY PCB.
- Board footprint (55 × 35 mm) fits lengthwise inside the 2" tube.
- Four user-programmable LEDs, visible through the acrylic housing (ADR
  0002), serve as a status indicator without extra components.

**Negative / trade-offs:**
- PRU firmware must be written fresh against the AM6254 reference manual
  and current PocketBeagle 2 community examples — the PRU toolchain and
  peripheral memory map are specific to this SoC.
- Whether `PMIC_POWER_BUTTON` is exposed on the expansion headers is
  unverified. GPIO-suspend/wake via a reed switch is used as the confirmed
  working approach instead of relying on it.

## Alternatives considered

**Raspberry Pi + separate microcontroller (e.g. Arduino) for timing** —
rejected: no on-board deterministic timing core, requiring an extra
component and more complex triggering between boards to achieve the same
precision.
