<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# ADR 0002 — Housing tube material: acrylic over aluminium

**Date:** 11 September 2026
**Status:** Accepted
**Decider:** Alex Nimmo Smith, Nimmo Smith Technologies Limited

*Note: this decision was made during initial hardware sourcing (around
June 2026) alongside ADR 0001, and is being formally recorded here
retrospectively.*

---

## Context

ADR 0001 established the Blue Robotics Series 2 tube/flange system but not
tube material. Blue Robotics offers both acrylic and aluminium variants.
CANARY's planned wireless charging and WiFi configuration interface both
need to work through the housing wall without a penetrator.

## Decision

Use the **acrylic** tube variant for both housings (not aluminium).

## Consequences

**Positive:**
- Wireless (inductive) charging works through the tube side wall.
- WiFi (RF) passes through the tube — no antenna penetrator needed.
- PocketBeagle 2's user LEDs are visible through the wall for status
  indication.
- Depth rating is adequate for CANARY's primary use cases (profiles, tows,
  bucket samples).

**Negative / trade-offs:**
- Lower depth rating than the aluminium variant (~300 m sensor / ~500 m
  window-limited) — aluminium remains a documented option for deeper
  deployments, at the cost of losing wireless charging, WiFi, and LED
  visibility.
- End caps and flanges are aluminium regardless (Blue Robotics standard),
  so the charging coil must sit against the cylindrical tube wall, not an
  end cap — constrains internal layout.

## Alternatives considered

**Aluminium throughout** — rejected as the default build: it defeats the
wireless charging and WiFi access that motivated this choice in the first
place. Remains available as a documented variant for deployments prioritising
depth over those features.
