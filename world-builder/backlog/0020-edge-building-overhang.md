---
id: 20
title: Buildings on a region edge overhang the terrain by up to 5 m
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M3
created: 2026-12-06
closed:
github:
---
## Problem
Buildings are kept by centroid-inside, so edge buildings stick out over the void.

## Done when
Edge buildings are clipped, dropped, or covered by a neighbouring region's terrain, with a test.

## Progress
2026-12-06: at internal seams the neighbour's terrain now covers the overhang, and each building is drawn by
exactly one region (D21; `tests/test_world.py`). Still open for the world's outer edges.
