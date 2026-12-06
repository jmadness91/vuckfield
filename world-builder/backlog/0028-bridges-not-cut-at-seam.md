---
id: 28
title: A bridge crossing a region seam would still end square instead of on the edge
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M5
created: 2026-12-06
closed:
github:
---
## Problem
Roads are cut exactly on the region edge (D22), but bridge ways keep the old path (`meshes.road_meshes`,
`bridges.is_bridge` branch): the deck's slab is built from the whole strip, which the cut would break. No bridge
crosses a seam today; one on a future seam would leave a gap or overlap there.

## Evidence
Reviewer, 2026-12-06 (re-review of commit c429168).

## Done when
A bridge crossing a seam is drawn up to the edge from both sides (slab included), and
`test_roads_carry_on_across_every_seam_without_a_gap_or_step` passes on a world with one.
