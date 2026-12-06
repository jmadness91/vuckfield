---
id: 3
title: Rivers and ponds are not drawn: the River Uck is a dry grass trench
state: closed
labels: [type:feature, area:pipeline, area:unreal, priority:p2]
milestone: M1
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
Nothing reads OSM `waterway=*` / `natural=water`, so the river channel under the High Street bridge is grass.

## Evidence
Screenshot `town-centre/bridge-side` (2026-12-06).

## Done when
River and pond surfaces are generated (flat water at a LIDAR-derived level) and render as water in Unreal;
`bridge-side` shows water under the deck.

## Resolution
`pipeline/vuckfield/water.py`: OSM water areas + waterway lines widened to width; level from the LIDAR
channel floor (25th percentile across, median-filtered, best never-rising fit downstream; lines drawn
uphill reversed; ponds flat). Dark glossy flat-colour material, no collision. town-centre: River Uck with its
weir step, streams, a reservoir; nursery-lane has none. UE 5.8.4 PASS; screenshots `bridge-side`,
`river-uck`. Also: auto-exposure clamped to EV100 1-3 (shade under trees washed scenes out).
