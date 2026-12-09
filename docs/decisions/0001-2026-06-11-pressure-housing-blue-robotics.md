<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# ADR 0001 — Pressure housing: Blue Robotics series 2 components

**Date:** 11 June 2026
**Status:** Accepted
**Decider:** Alex Nimmo Smith, Nimmo Smith Technologies Limited

---

## Context

CANARY requires a depth-rated pressure housing to protect the laser, camera,
and electronics during deployment in the water column. The housing must:

- be rated to at least 100 m depth
- accommodate the laser, camera module, and control electronics
- provide optical access for holographic imaging (transparent port or window)
- allow for easy field servicing and battery/media access
- be reproducible by the community without specialist manufacturing

The primary development goal at this stage is a working, field-deployable
prototype as quickly as possible. Bespoke mechanical design of a custom housing
introduces significant development time and tooling cost before the optical and
electronic design is itself validated.

---

## Decision

Use **Blue Robotics Series 2 aluminium tube and flange components** for the
initial prototype housing.

Blue Robotics components are:

- readily available off the shelf with short lead times
- depth-rated to 100 m (Series 2 standard configuration)
- well-documented, with a large community of existing users in the ROV and
  ocean instrumentation space
- modular — tube lengths, end caps, and flanges can be combined and reconfigured
  without custom tooling
- compatible with standard O-ring face seals, which are straightforward to
  service in the field

The 2-inch (inner diameter ~50 mm) and 3-inch (inner diameter ~75 mm) tube
series provide sufficient internal volume for the planned optical and electronic
components at prototype scale.

---

## Consequences

**Positive:**
- Significantly shorter path to a working field prototype
- Community reproducibility: anyone building from the open CANARY designs can
  source the same housing components without specialist fabrication
- Proven sealing performance reduces risk in early wet testing
- Existing Blue Robotics documentation and community resources are available

**Negative / trade-offs:**
- Per-unit component cost is higher than a bespoke manufactured housing would
  be at volume; this is acceptable at prototype and small-batch scale but would
  limit margin in a commercial assembled product
- Internal geometry is constrained by available tube diameters; optical path
  layout must be designed around these dimensions
- Aesthetic and form-factor are dictated by the Blue Robotics catalogue rather
  than optimised for CANARY specifically

**Future path:**
Once the optical and electronic design is validated with Blue Robotics
housings, a bespoke pressure housing will be designed from scratch. This
would be optimised for CANARY's specific internal geometry, lower manufacturing
cost at volume, and potentially tighter depth rating or alternative materials.
The bespoke housing is anticipated as the basis for a commercially assembled
product variant marketed by Nimmo Smith Technologies Limited. That housing
design would be new IP developed independently by NST Ltd post-prototype
validation.

The Blue Robotics-based design remains the reference open-source configuration
and will continue to be documented and maintained for community use.

---

## Alternatives considered

**Custom-machined housing from the outset** — rejected at this stage: introduces
significant design and lead time before the optical path is validated, and
requires detailed mechanical drawings before the internal component layout is
finalised.

**COTS scientific instrument housings** (e.g., Satlantic/Sea-Bird style) —
not readily available as components; intended for integration into complete
instruments rather than custom builds.

---

## Amendments

**9 December 2026 — tube material and size.** The tubes are cast acrylic, not
aluminium (see [ADR 0002](0002-2026-09-11-acrylic-housing-material.md)). Both
housings use the 2-inch size.

---

*This record is part of the CANARY design decision log. See `docs/decisions/`
for the full index.*
