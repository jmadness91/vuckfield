---
id: 19
title: Roads sit ~1 m north of where the LIDAR puts them
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
One OSM shift per region is fitted to buildings (traced from roofs); roads prefer 0 to +1 m less (D10).

## Done when
Roads get their own shift (or snap to LIDAR road edges) and the reviewer's road-vs-LIDAR measure is under 0.3 m.

## Progress
2026-12-06: the per-region shifts also make a street jog sideways where it crosses a seam: 0.46 m at
nursery-lane | new-town, 0.32 m at new-town | town-centre (the world walk's `seam_gaps_m`). A road shift
fitted to LIDAR would shrink both.
