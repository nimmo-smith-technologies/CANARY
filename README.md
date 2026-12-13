<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

<img src="docs/branding/canary-logo.svg" alt="CANARY" width="720">

# CANARY

*Plankton are canaries in the coal mine of ocean health: they respond quickly to
changes in their surroundings, and zooplankton have been called "beacons of
climate change" ([Richardson, 2008](https://academic.oup.com/icesjms/article/65/3/279/787309)).*

**An open-source holographic particle sensor for accessible ocean monitoring.**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24990310.svg)](https://doi.org/10.5281/zenodo.24990310)

<a href="https://certification.oshwa.org/uk000095.html"><img src="docs/images/certification-mark-UK000095-wide.svg" alt="OSHWA certification mark, UK000095" width="240"></a>

CANARY version 0.1 is certified open source hardware: OSHWA UID
[UK000095](https://certification.oshwa.org/uk000095.html).

<img src="docs/images/canary-instrument.jpg" alt="The CANARY instrument resting on a rock beside a rock pool: two clear tubes joined by a short open section" width="720">

**A compact, self-contained, hand-deployable instrument of about 1 kg, low-cost,
low-maintenance, robust and flexible: designed to image particles from about
12 µm to 2 mm in diameter, freely suspended within a 0.41 mL sample volume (with the 50 mm
spacer), at up to 5 frames a second, to a design depth of 100 m.** Charging is
wireless and data come off over WiFi, so the housings stay closed in routine use.

CANARY is a low-cost instrument for imaging and measuring suspended particles —
including plankton — in water. The aim is simple: take a capability that has
until now meant expensive, specialist equipment, and make it open, affordable and
deployable widely enough to genuinely broaden who gets to monitor the ocean —
from researchers and regulators to operators and citizen scientists.

CANARY is an in situ instrument: water passes through an open gap, whose width is
configurable, so particles and their distribution are recorded in their natural
environment with as little disruption as possible. It is designed for flexible use:
in the lab, dipped into a bucket, hand-lowered from a small boat, dock or bridge,
towed, mounted on other instrument frames or on autonomous underwater or surface
vehicles, or even "dipped" from an aerial drone.

CANARY was inspired by, and complements, other open hardware projects for
oceanography, including [Maker Buoy](https://www.makerbuoy.com),
[PlanktoScope](https://www.planktoscope.org) and
[OpenCTD](https://github.com/OceanographyforEveryone/OpenCTD).

The designs, software and documentation here are openly licensed so that anyone
can build, study, improve and even sell devices based on them. The CANARY name
tells people where an instrument comes from; the
[trademark policy](TRADEMARKS.md) explains when your build can carry it.

> **Status: work in progress.** A prototype is built and working. The step-by-step
> build and user guides are not written yet, and the designs may change.
>
> - Both housings have passed a vacuum test.
> - The instrument has had a first test in a tank and a first field test.
> - It has **not** been depth tested.
> - Measurements are not calibrated or validated. The on-board preview is for
>   checking the optical path and looking through data. Processing for results is
>   intended to use [PyOPIA](https://github.com/SINTEF/pyopia), directly or through
>   [pyopia-gui](https://github.com/nimmo-smith-technologies/pyopia-gui) (a graphical
>   interface) or [pyopia-web](https://nimmosmith.co.uk/pyopia-web/) (in a web
>   browser, for quick looks).

<img src="docs/images/canary-field-test.jpg" alt="CANARY submerged in a shallow rock pool" width="480">

*First field test. The two windows are 50 mm apart.*

<img src="docs/images/canary-web-preview.png" alt="The web interface on a phone, showing a reconstructed brine shrimp nauplius with a 200 µm scale bar" width="320">

*The instrument's web interface on a phone: a preview reconstruction of a brine
shrimp (_Artemia salina_) nauplius, recorded in the lab.*

## What's in this repository

| Path        | Contents                                          | Licence            |
|-------------|---------------------------------------------------|--------------------|
| `src/`      | Processing software and microcontroller firmware  | `GPL-3.0-or-later` |
| `hardware/` | Mechanical CAD and electronic / PCB design files  | `CERN-OHL-S-2.0`   |
| `docs/`     | Documentation, build guides and drawings          | `CC-BY-SA-4.0`     |

See [LICENSING.md](LICENSING.md) for how the three licences fit together, and
[CONTRIBUTING.md](CONTRIBUTING.md) if you'd like to get involved.

## CANARY-explorer

[CANARY-explorer](https://github.com/nimmo-smith-technologies/CANARY-explorer) is a
free, open-source (`AGPL-3.0-or-later`) viewer for the data CANARY records (folders of
TIFF frames with an `events.log`). It provides the Preview page for data on a computer or mobile device:
step through frames, reconstruct one depth plane at a time, zoom, show a grid, measure
and save a view.

- Offline zips for Linux x86_64, Windows x86_64 and macOS arm64 are on the
  [latest release](https://github.com/nimmo-smith-technologies/CANARY-explorer/releases/latest).
- The same viewer runs in a browser at
  [nimmosmith.co.uk/CANARY-explorer](https://nimmosmith.co.uk/CANARY-explorer/). It works
  offline and installs as a home-screen app.
- [Sample data](https://github.com/nimmo-smith-technologies/CANARY-explorer/releases/tag/sample-data)
  (`CC-BY-SA-4.0`) is available for trying it.

## Getting started

A step-by-step build guide will be added shortly. Meanwhile, these cover the parts
of a build:

- [Bill of materials](docs/bom.md): parts, tools and approximate cost.
- [Printed parts](hardware/mechanical/exports/print/README.md): the files to print.
- [Camera-housing board](hardware/electronics/camera-pcb/README.md) and
  [laser driver board](hardware/electronics/laser-driver/README.md).
- [SD card image](src/image/README.md) and [firmware and software](src/README.md).
- [Troubleshooting](docs/troubleshooting.md).
- [Design decisions](docs/decisions/INDEX.md).

## Support, assembled and custom versions

CANARY is free to build from this repository. Nimmo Smith Technologies Limited
also offers, on a paid basis:

- support with building and using the instrument;
- assembled instruments;
- custom versions for particular needs.

Enquiries: [info@nimmosmith.co.uk](mailto:info@nimmosmith.co.uk).

## Safety

**Building or using CANARY involves hazards. Anyone doing either is responsible
for working safely and for complying with the law where they are.**

- **Laser.** The laser module is a **Class 3B** laser (660 nm, visible red).
  In normal operation, with the settings available in the web interface, the
  pulses are calculated to be below the Class 1 limit; this has not been checked
  by measurement or formal classification. There is no hardware interlock: the
  limits on laser output are set in software, and a fault could leave the laser
  on continuously, where direct or reflected light can injure eyes. A revision
  of the laser driver board that limits the energy of each pulse in hardware,
  using a capacitor-fed laser supply, is under development
  ([#50](https://github.com/nimmo-smith-technologies/CANARY/issues/50)); the
  present board relies on software for these limits. The beam
  crosses the open gap between the two housings. Never look into the beam or put
  reflective objects in it, and keep the laser housing closed while the
  instrument is powered. The instrument must be kept switched off during any
  change to the sample volume size, where the laser housing may be separated from
  the camera housing.
- **Battery.** The instrument holds a lithium polymer cell in a sealed housing.
  The camera housing, which holds the cell, has a pressure relief valve to limit
  any build-up of pressure. The battery input has no reverse-polarity protection.
  The charger does not sense the cell's temperature: charge only within the cell
  maker's range, no warmer than 45 °C. Do not use a damaged or swollen cell.
- **Pressure and water.** The instrument has not been depth tested. The depth
  rating of the bought housing parts is not a rating for a home-built instrument.
  A housing that has leaked may hold pressure: open it
  with care.

The designs have not been assessed, classified or certified to any safety
standard, and CANARY is not a safety-certified product. The OSHWA certification
concerns open-source publication and licensing, not safety or performance.
Everything here is provided as is, without warranty and without liability, as
set out in the [licences](LICENSING.md).

## Licensing

CANARY is released under reciprocal ("share-alike") licences — you're free to
use, modify, build and sell what you find here, provided modifications are shared
back under the same terms and origin is properly attributed. Full detail is in
[LICENSING.md](LICENSING.md).

## Trademark

CANARY® is a registered trademark of Nimmo Smith Technologies Limited (UK
trade mark no. UK00004396204, registered in Class 9). The open licences cover
the code and design files; they don't grant any right to the CANARY name or logo.
Factual references need no permission, nor do builds that are not sold or supplied
to others and are unmodified or have their changes offered back to the project.
Other uses do. See the [trademark policy](TRADEMARKS.md).

## Acknowledgements

CANARY builds on, among others:

- [PocketBeagle 2](https://www.beagleboard.org/boards/pocketbeagle-2) from
  BeagleBoard.org, and Texas Instruments' PRU compiler and linker files.
- [Blue Robotics](https://bluerobotics.com/) watertight enclosures, sensors and
  CAD models.
- [FreeCAD](https://www.freecad.org/) and [KiCad](https://www.kicad.org/).
- [NumPy](https://numpy.org/) and [SciPy](https://scipy.org/).
- [PyOPIA](https://github.com/SINTEF/pyopia), for processing recorded holograms
  away from the instrument, directly or through
  [pyopia-gui](https://github.com/nimmo-smith-technologies/pyopia-gui) (a graphical
  interface) or [pyopia-web](https://nimmosmith.co.uk/pyopia-web/) (in a web
  browser, for quick looks).

Reference cited above:

- Richardson, A. J. (2008). In hot water: zooplankton and climate change.
  _ICES Journal of Marine Science_, 65(3), 279–295.
  <https://doi.org/10.1093/icesjms/fsn028>

---

CANARY is a project of [Nimmo Smith Technologies Limited](https://nimmosmith.co.uk).
Copyright © 2026 Nimmo Smith Technologies Limited and contributors.
