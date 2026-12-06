---
id: 5
title: No trees or vegetation anywhere
state: open
labels: [type:feature, area:pipeline, area:unreal, priority:p2]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
Ridgewood and the town centre are full of trees; the model has none, which is most of why it reads as a diagram.

## Evidence
Every screenshot (2026-12-06). Data is available: LIDAR DSM - DTM where there is no building or road gives
canopy position and height; OSM has `natural=tree`, `natural=wood`, `landuse=forest`.

## Done when
Tree instances (foliage or instanced meshes) are placed from LIDAR canopy at plausible heights, and the
overview screenshots show tree cover where aerial imagery does.
