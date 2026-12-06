---
id: 3
title: Rivers and ponds are not drawn: the River Uck is a dry grass trench
state: open
labels: [type:feature, area:pipeline, area:unreal, priority:p2]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
Nothing reads OSM `waterway=*` / `natural=water`, so the river channel under the High Street bridge is grass.

## Evidence
Screenshot `town-centre/bridge-side` (2026-12-06).

## Done when
River and pond surfaces are generated (flat water at a LIDAR-derived level) and render as water in Unreal;
`bridge-side` shows water under the deck.
