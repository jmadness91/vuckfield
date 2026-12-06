---
id: 5
title: No trees or vegetation anywhere
state: closed
labels: [type:feature, area:pipeline, area:unreal, priority:p2]
milestone: M1
created: 2026-12-06
closed: 2026-12-06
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

## Resolution
`pipeline/vuckfield/trees.py`: trees from the first-return DSM canopy (peaks with non-maximum suppression;
kept only if crown-wide and penetrable; street trees nudged to the verge). nursery-lane 698, town-centre
3146 (median 8.2 / 10.3 m). Unreal instances a trunk (collides) and 3 crown variants (no collision).
UE 5.8.4: all trees placed, both walks still PASS, screenshots show tree cover. Stylised crowns; species
and shape (conifers, hedges) are not modelled yet.
