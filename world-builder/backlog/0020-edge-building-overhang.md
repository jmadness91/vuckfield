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
