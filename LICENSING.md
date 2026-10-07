# Licensing

CANARY® is an open project from Nimmo Smith Technologies Limited. It is released
under reciprocal ("share-alike") licences: you are free to use, study, modify,
build and sell what you find here — but if you distribute a modified version you
must release your changes under the same terms, and you must keep the notices
that show where the work originated.

Different parts of the project use the licence appropriate to their type:

| Path         | Contents                                          | Licence                                              | SPDX identifier      |
|--------------|---------------------------------------------------|------------------------------------------------------|----------------------|
| `src/`       | Processing software and microcontroller firmware  | GNU General Public License v3.0 or later             | `GPL-3.0-or-later`   |
| `hardware/`  | Mechanical CAD and electronic / PCB design files  | CERN Open Hardware Licence v2 – Strongly Reciprocal  | `CERN-OHL-S-2.0`     |
| `docs/`      | Documentation, build guides and drawings          | Creative Commons Attribution-ShareAlike 4.0          | `CC-BY-SA-4.0`       |

Full, unmodified licence texts are held in the `LICENSES/` directory. Each file
should also carry an SPDX header identifying its licence, for example:

```
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
```

## Why three licences

A single software licence such as the GPL does not translate cleanly to
mechanical or electronic design files: copyright behaves differently for
physical designs than for code, so the GPL's "source code" machinery has weak
and uncertain purchase on CAD and PCB files. Each layer therefore uses the
licence built for it, while keeping the same reciprocal, attribution-required
philosophy throughout. All three require that anyone redistributing a modified
version (a) releases their modifications under the same licence, and (b) retains
the notices showing the original source.

## Trademark

CANARY® is a registered trademark of Nimmo Smith Technologies Limited — UK
trade mark no. UK00004396204, registered 21 August 2026 (effective from the
filing date of 2 June 2026) in Class 9, covering "digital imaging instrument
for the measurement of suspended particles including plankton." The licences
above grant rights to the copyrighted works and design files **only** — they
do not grant any right to use the CANARY name or marks.

You may build, modify and sell devices based on these designs under the relevant
licence. You may state truthfully that your work is *based on* or *derived from*
CANARY. You may **not** present your version as an official CANARY product, or in
any way that implies endorsement by, or origination from, Nimmo Smith
Technologies Limited. Honest attribution of origin is required; misrepresentation
of origin is not.

The CANARY logo (`docs/branding/`) is likewise not licensed. The instrument's web
interface shows the CANARY logo and a trademark notice by default, and the unit
names its WiFi network, hostname and system ID with the CANARY prefix. A build that
is not an official CANARY product must replace the logo and notice and set its own
brand name, as described in [`docs/branding/README.md`](docs/branding/README.md).

## Contributions

Contributions are welcome, under the licence applicable to the part of the
project they affect. By contributing you confirm you have the right to do so; a
Developer Certificate of Origin (DCO) sign-off is used to record this (see
`CONTRIBUTING.md`).

---

Copyright © 2026 Nimmo Smith Technologies Limited.
