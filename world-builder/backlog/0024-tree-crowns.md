---
id: 24
title: Tree crowns are opaque balls: black undersides, one shape for every tree
state: closed
labels: [type:feature, area:pipeline, area:unreal, priority:p3]
milestone: M1
created: 2026-12-06
closed: 2026-12-07
github:
---
## Problem
Crowns are solid lumpy spheres, so their undersides are near-black in shade and every tree is the same
broadleaf shape (no conifers, hedges, or species).

## Evidence
Screenshots `bridge-side`, `river-uck` (2026-12-06).

## Done when
Crowns let light through (foliage cards or a two-sided subsurface material) and at least conifer vs
broadleaf is chosen from the LIDAR crown shape; screenshots under trees no longer show black canopies.

## Resolution
Commits 4c224ef, 1114121, 3b4ef33, 8b79caa, f636865, c4749fc, 5c19f8a; decisions D25, D26. Crowns are cut-out
leaf / needle cards (glTF MASK, double-sided) on a generated Two Sided Foliage material, with distance-field
lighting off; the sky light is 2.0. Under-crown pixels below 25/255: 3-65 % (median luminance 19-45), from
72-96 % (median 2-6), measured by the reviewer and by `canopy_dark` on river-uck, bridge-side, roundabout; the
canopies read as shaded green foliage. Conifer vs broadleaf IS chosen from LIDAR, but by crown density (an
evergreen stops the pulses in a leaf-off survey: 15-22 % conifers), not by crown shape as written above: shape
did not separate the trees at 1 m (D25). Owner to confirm that is acceptable. Reviewer PASS after three rounds.
