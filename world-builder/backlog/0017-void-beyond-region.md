---
id: 17
title: Empty void beyond the region reads as sea from the air
state: open
labels: [type:feature, area:unreal, priority:p3]
milestone: M3
created: 2026-12-06
closed:
github:
---
## Problem
Terrain ends at the region edge; beyond it the sky atmosphere shows through, which looks like sea.

## Evidence
Screenshots `aerial-high-street`, `nursery-lane/overview` (2026-12-06).

## Done when
A low-detail surround (e.g. coarse LIDAR terrain a few km out) or neighbouring regions fill the horizon.

## Progress
2026-12-06: the joined world (D20, `L_uckfield`) fills the horizon between the three regions; the void still
shows past the world's outer edges (`screenshots/world/new-town--aerial.png`, west of New Town).
