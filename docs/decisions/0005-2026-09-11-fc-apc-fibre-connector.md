<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# ADR 0005 — Fibre connector: FC/APC over FC/PC

**Date:** 11 September 2026
**Status:** Accepted
**Decider:** Alex Nimmo Smith, Nimmo Smith Technologies Limited

*Note: this decision was made during initial hardware sourcing (around
June 2026), and is being formally recorded here retrospectively.*

---

## Context

In-line digital holographic imaging is sensitive to light reflected back
into the laser fibre, which adds coherent noise to the hologram background.
Standard FC/PC (flat-polish) connectors reflect a small fraction of light
straight back down the fibre axis.

## Decision

Use **FC/APC** (8° angled-polish) fibre connectors and adapters throughout
the laser path.

## Consequences

**Positive:**
- The angled polish deflects reflected light out of the fibre's numerical
  aperture, essentially eliminating back-reflection noise from the
  hologram background.

**Negative / trade-offs:**
- The 8° polish refracts the *output* beam by ~3.71° off-axis (Snell's law
  at the glass/air interface). Uncorrected, this would displace the beam
  ~3.2 mm across a 50 mm sample path — enough to walk it off the sensor.
- Requires the collimating mount's FC/APC socket bore to be printed at a
  matching 3.71° compensating tilt, aligned to the connector's keyed
  orientation — added mechanical complexity in the 3D-printed mount versus
  a straight FC/PC bore.

## Alternatives considered

**FC/PC** — rejected: mechanically simpler (no tilt compensation needed),
but reintroduces back-reflection noise directly into the measurement, which
is the more serious problem for hologram quality.
