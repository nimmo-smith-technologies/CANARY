<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Demo data

Two example runs, one frame each, copied into the data store by `../install.sh` the first time it runs (see `src/README.md`, Data store).
Both were recorded with a CANARY instrument and the collimator of the fibre test jig, with the whisker of a cat in the sample volume: the
station ID in the metadata is `Demo`.

| Run | Whisker in focus at (refractive index 1.0, air) | Frame |
|---|---|---|
| `demo_whisker_7.25mm` | 7.25 mm | seq 0 of a 5-frame run at 1 Hz |
| `demo_whisker_47mm` | 47.0 mm | seq 0 of a 3-frame run at 1 Hz |

The depths are from the Preview page's reconstruction (the plane where the whisker is sharpest), with the whisker in air, and agree with the distances measured by calliper. The
frames record `refractive_index=1`, so the Preview page sets its refractive index to 1.0 for them by itself. The frames are as recorded: each carries its own SHA-256
(`tools/verify_frames.py` checks them), so they must not be edited or the check fails. The metadata includes the recording instrument's system ID. Laser: 60 % current,
0.2 us pulse; exposure 100 us; gain 0.

Licence: CC-BY-SA-4.0 (the frames cannot carry a header of their own).
