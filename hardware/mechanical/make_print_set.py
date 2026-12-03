# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Collects the files to print into exports/print/ (one folder per assembly, one file per part, each already in its print orientation) and writes exports/print/README.md with the quantities.
Run after regenerating the parts (plain Python, no FreeCAD):

    python3 make_print_set.py

Everything in exports/print/ is a copy: the sources are the scripts in parts/ and the STL files they write under exports/stl/. The list below is the one place that says which part is
printed, how many and from which file; a part that is not in it is not printed.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STL = os.path.join(HERE, "exports", "stl")
OUT = os.path.join(HERE, "exports", "print")

# (folder, file name in the print set, source under exports/stl, quantity, note)
PARTS = [
    ("laser-housing", "laser_frame.stl", "housing-mounts/print/laser_cage_print.stl", "1", "front face on the bed (built towards -X)"),
    ("laser-housing", "laser_module_clamp.stl", "housing-mounts/print/laser_module_clamp_print.stl", "1", "rear face down; lower half of the laser-module clamp"),
    ("laser-housing", "laser_board_clamp.stl", "housing-mounts/print/laser_board_clamp_print.stl", "1", "rear face down; holds the driver board's rear end"),
    ("laser-housing", "collimator_cell.stl", "collimator/print/collimator_v1_cell_print.stl", "1", "ring's rear face down"),
    ("laser-housing", "collimator_tube.stl", "collimator/print/collimator_v1_tube_print.stl", "1", "rear face down; screw lugs at 110, 230 and 350 degrees"),
    ("laser-housing", "collimator_collar.stl", "collimator/print/collimator_v1_collar_print.stl", "1", "rear face down"),
    ("camera-housing", "camera_mount.stl", "housing-mounts/print/camera_housing_mount_print.stl", "1", "X = 0 face (the bulkhead end) on the bed"),
    ("camera-housing", "camera_cage.stl", "housing-mounts/print/camera_cage_print.stl", "1", "continuous ring on the bed, the posts for the camera screws rising from it"),
    ("camera-housing", "camera_sensor_retainer.stl", "housing-mounts/print/camera_retainer_print.stl", "1", "goes on the camera board's sensor side"),
    ("both-housings", "desiccant_cage_base.stl", "housing-mounts/print/desiccant_cage_base_print.stl", "2", "one per housing; standing on end A; the eye on end B is for drawing the cage out (it goes in end B towards the open end: turned round in the laser frame)"),
    ("both-housings", "desiccant_cage_lid.stl", "housing-mounts/print/desiccant_cage_lid_print.stl", "2", "one per housing; flat"),
    ("external", "spacer_spine_50mm_plain.stl", "housing-spacer/print/housing_spine_print.stl", "2", "unbranded spine; on its side; solid; the tie slots and cable recess are on its +Y edge: both spines go on with them up (the second turned end for end about the vertical). Print this or the inlay and mark pair below, not both"),
    ("external", "spacer_spine_50mm_inlay.stl", "housing-spacer/print/housing_spine_inlay_print.stl", "2", "branded spine, body with the pocket for the mark on its outer face; same placement as the mark: load both into the slicer together as one object of two parts"),
    ("external", "spacer_spine_50mm_mark.stl", "housing-spacer/print/housing_spine_mark_print.stl", "2", "the CANARY mark that fills the inlay's pocket, flush with the strap (so it shows by colour only); print in a second colour"),
    ("external", "spacer_lock_ring.stl", "housing-spacer/print/lock_ring_print.stl", "2", "wider front face down, so the filament runs round the ring and nothing overhangs"),
    ("external", "ballast_clamp.stl", "housing-spacer/ballast_clamp.stl", "2 (optional)", "ballast clamp, one per housing, behind the lock ring: two M12 hex bolts at 30 degrees either side of the bottom (ballast on their threads, and feet to stand the instrument on a hard bottom or deck); on its lower face, axis up; the hexagon pockets bridge 18 mm"),
    ("external", "window_cap.stl", "window-cap/print/window_cap_print.stl", "2", "one per housing, over the window while the spines are off: it rests on the screw heads and four tabs clip into the collar's recesses; disc down, tabs up, with support under the barbs; PETG"),
    ("external", "lifting_clamp_plain.stl", "housing-spacer/lifting_clamp.stl", "2", "unbranded clamp, one per housing; on its lower face, axis up; the cable pass is on one side (both clamps go on with the same orientation). Print this or the inlay and lettering pair below, not both"),
    ("external", "lifting_clamp_inlay.stl", "housing-spacer/lifting_clamp_inlay.stl", "2", "branded clamp, body with the pockets for the lettering; same placement as the lettering: load both into the slicer together as one object of two parts"),
    ("external", "lifting_clamp_lettering.stl", "housing-spacer/lifting_clamp_mark.stl", "2", "the CANARY lettering (one word each side) that fills the pockets and stands 0.6 mm proud; print in the body's filament or in a second colour"),
    ("external", "spacer_spine_25mm_optional.stl", "housing-spacer/print/housing_spine_25mm_print.stl", "2 (optional)", "the short spine, for more turbid water; used instead of the 50 mm one's pair"),
    ("external", "spacer_spine_12.5mm_optional.stl", "housing-spacer/print/housing_spine_12.5mm_print.stl", "2 (optional)", "the shortest spine (12.5 mm between the windows), for still more turbid water, unbranded; used instead of the 50 mm one's pair; on its side, as the 25 mm one"),
    ("dock", "laser_rear_stand.stl", "stands/print/laser_rear_stand_print.stl", "1", "supports the laser housing's rear flange at the dock's axis height so that the instrument stands level; flange end (the end with the two tabs) down, tabs into the flange's two lower recesses; use a brim"),
    ("dock", "dock_tx_coil_holder.stl", "dock/print/tx_coil_holder_print.stl", "1", "the dock's cradle for the transmitter coil"),
    ("dock", "dock_concept_half_L_plain.stl", "dock/print/dock_half_L_print.stl", "1", "concept draft (2026-12-01, rev 3): the left half, no branding; outer (logo) face on the bed; three M3 x 12 screws and nuts join the halves (head wells in this half)"),
    ("dock", "dock_concept_half_L_inlay.stl", "dock/print/dock_half_L_inlay_print.stl", "1", "the left half with the pockets for the logo and name; same placement as the mark: load both together as one object of two parts"),
    ("dock", "dock_concept_half_L_mark.stl", "dock/print/dock_half_L_mark_print.stl", "1", "logo and CANARY for the left side, flush with the outer face; print in a second colour"),
    ("dock", "dock_concept_half_R_plain.stl", "dock/print/dock_half_R_print.stl", "1", "concept draft (2026-12-01, rev 3): the right half, no branding; outer (logo) face on the bed; three M3 x 12 screws and nuts join the halves (nut channels in this half)"),
    ("dock", "dock_concept_half_R_inlay.stl", "dock/print/dock_half_R_inlay_print.stl", "1", "the right half with the pockets for the logo and name; same placement as the mark: load both together as one object of two parts"),
    ("dock", "dock_concept_half_R_mark.stl", "dock/print/dock_half_R_mark_print.stl", "1", "logo and CANARY for the right side, flush with the outer face; print in a second colour"),
    ("bench-tools", "flange_trough.stl", "test-jigs/print/flange_trough_trough_print.stl", "1", "collimation trough (the end user's procedure)"),
    ("bench-tools", "flange_trough_slit_target.stl", "test-jigs/print/flange_trough_target_print.stl", "1", "slit target for the trough"),
    ("bench-tools", "flange_wedge.stl", "test-jigs/print/flange_wedge_print.stl", "1 per flange in the trough", "takes up the play behind the lugs"),
    ("accessories", "magnet_holder_fit_test.stl", "magnet-holder/print/magnet_holder_fit_test_print.stl", "1", "optional: print to tune the fit if the holder's magnet is loose or too tight: three pockets for the 13.0 x 4.5 mm on-off magnet with rib tips on 12.7, 12.8 and 12.9 (engraved); use the one that holds the magnet firmly but lets it be pressed in by hand, and set MH_RIB_TIP in magnet_holder.py"),
    ("accessories", "magnet_holder_plain.stl", "magnet-holder/print/magnet_holder_print.stl", "1", "the on-off magnet's holder (paddle with a lanyard hole), unbranded; top face down, pocket up. Print this or the inlay and mark pair, not both"),
    ("accessories", "magnet_holder_inlay.stl", "magnet-holder/print/magnet_holder_inlay_print.stl", "1", "the same with the pockets for the logo and CANARY on its top face; same placement as the mark: load both together as one object of two parts"),
    ("accessories", "magnet_holder_mark.stl", "magnet-holder/print/magnet_holder_mark_print.stl", "1", "the logo's mark and CANARY, flush with the top face; print in a second colour"),
    ("bench-tools", "cuvette_holder.stl", "test-jigs/print/cuvette_holder_print.stl", "1", "holds a 12.25 x 12.50 x 45 mm cuvette in a main groove of the trough (the laser flange in groove 3, the camera flange in 6, the holder in 5); top face (the flat one with the lugs) down, no supports; the C marks the camera side"),
    ("bench-tools", "cuvette_base.stl", "stands/print/cuvette_base_print.stl", "1", "stands on the table in the gap between the windows of the assembled, level instrument and holds the bottom of the cuvette (pocket floor 22.5 below the axis); foot down, no supports; the C marks the camera side"),
    ("bench-tools", "offset_target.stl", "test-jigs/print/offset_target_print.stl", "1", "slit target for the Offset page: held flat on the camera window and then on the laser window without turning it (flush slit side towards the camera, recessed side with the L towards the laser; holes for the top and bottom screw heads, handle at the top); flush side down on the bed, black or dark filament"),
    ("bench-tools", "beam_target.stl", "test-jigs/print/beam_target_print.stl", "1", "bench check of the beam diameter; not part of the instrument"),
    ("bench-tools", "camera_cage_dummy_board.stl", "housing-mounts/print/camera_cage_board_dummy_print.stl", "1", "dummy camera board for fit checks"),
]
TITLES = {
    "laser-housing": "Laser housing",
    "camera-housing": "Camera housing",
    "both-housings": "Both housings",
    "external": "External: spacer and lifting clamps",
    "dock": "Dock",
    "accessories": "Accessories",
    "bench-tools": "Bench tools (not part of the instrument)",
}


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    missing = []
    for folder, name, src, qty, note in PARTS:
        s = os.path.join(STL, src)
        if not os.path.exists(s):
            missing.append(src)
            continue
        os.makedirs(os.path.join(OUT, folder), exist_ok=True)
        shutil.copy2(s, os.path.join(OUT, folder, name))
    lines = [
        "<!--",
        "SPDX-License-Identifier: CERN-OHL-S-2.0",
        "SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited",
        "-->",
        "",
        "# Print set",
        "",
        "Every file here is a copy, already in its print orientation, made by `make_print_set.py` from the STL files that the scripts in `parts/` write under `exports/stl/`. This list is the",
        "only statement of what is printed and how many: a part that is not here is not printed. Regenerate the parts first, then run `python3 make_print_set.py`.",
        "Holes for M3 screws are 3.6 mm in diameter.",
        "Parts that go inside a housing for a vacuum or leak test must be printed solid: with sparse infill (as used for fit checks) the cavities hold air that bleeds out under vacuum and looks like a leak.",
        "",
    ]
    for folder in TITLES:
        rows = [p for p in PARTS if p[0] == folder and p[2] not in missing]
        if not rows:
            continue
        lines += ["## " + TITLES[folder], "", "| File | Quantity | Note |", "|------|----------|------|"]
        lines += ["| `%s/%s` | %s | %s |" % (f, n, q, t) for f, n, s, q, t in rows]
        lines.append("")
    with open(os.path.join(OUT, "README.md"), "w") as fh:
        fh.write("\n".join(lines))
    print("print set: %d files in %s" % (len(PARTS) - len(missing), OUT))
    if missing:
        print("missing sources: " + ", ".join(missing), file=sys.stderr)
        sys.exit(1)


main()
