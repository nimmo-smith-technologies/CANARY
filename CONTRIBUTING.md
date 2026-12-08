<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Contributing to CANARY

First — thank you for thinking about it. CANARY exists to put capable ocean
sensing into as many hands as possible, and it gets better every time someone
improves the code, refines a design, sharpens the documentation, or shares data
from a real deployment. Contributions of every kind are welcome, including a
clearly-written issue when something doesn't work.

## The deal

CANARY is released under reciprocal ("share-alike") licences — see
[LICENSING.md](LICENSING.md) for the full picture. In short, whatever you
contribute goes out under the same licence as the part of the project it
touches:

- changes to `src/` → `GPL-3.0-or-later`
- changes to `hardware/` → `CERN-OHL-S-2.0`
- changes to `docs/` → `CC-BY-SA-4.0`

You keep the copyright in what you contribute. We don't ask you to sign your
rights over to anyone — contributing here doesn't hand your work to Nimmo Smith
Technologies Limited, it simply adds it to the shared, openly-licensed project.
That's the whole point: what goes in stays open, for you and for everyone after
you.

## Signing off your work (DCO)

Rather than a contributor licence agreement, CANARY uses the **Developer
Certificate of Origin** — a lightweight, widely-used way of confirming that what
you're contributing is yours to give. There's nothing separate to sign; you just
add a `Signed-off-by` line to each commit, which `git` does for you with `-s`:

```
git commit -s -m "Describe your change"
```

That appends a line like:

```
Signed-off-by: Your Name <you@example.com>
```

By signing off you're certifying, in plain terms, that you wrote the
contribution (or otherwise have the right to submit it) and that you're happy
for it to be included under the project's licence. The full, canonical text is
at developercertificate.org.

Please use a real name and a working email — the sign-off is a record of
provenance, and keeping that record clean is something this project cares about.

## How to contribute

1. **For anything substantial, open an issue first.** A quick discussion before
   you build saves everyone effort, and it's the best way to check a change fits
   the direction of the project.
2. **Fork, branch, and work in small, clear commits.** Sign each one off (`-s`).
3. **Open a pull request** describing what you changed and why. Link the issue if
   there is one.
4. **New files need an SPDX header** identifying their licence (see
   [LICENSING.md](LICENSING.md) for the one-line format). This keeps the
   per-file licensing unambiguous.

## A note on hardware and design contributions

For anything in `hardware/`, please contribute the **editable source design**,
not just an exported PDF, STL or Gerber. The reciprocal licence is built around
recipients being able to study and modify the actual design files, so the source
is what matters. Note the toolchain and format you've used so others can open it.

## Questions

Please review all Discussions and Issues first, to see whether what you're about
to ask has already been answered. Otherwise, open a new **Issue** for matters
associated with current designs, or start a new **Discussion** for general
questions or feature requests.
