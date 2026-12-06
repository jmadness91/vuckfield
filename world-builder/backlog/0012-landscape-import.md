---
id: 12
title: Import a region's heightmap as a Landscape (verify D12's settings)
state: open
labels: [type:learning, area:unreal, priority:p3, needs:owner]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
The heightmap export and its import settings have never been tried in Unreal; one setting (the New
Landscape location is the centre) rests on memory of Unreal's source.

## Evidence
README "terrain as a Landscape"; D12.

## Done when
The owner imports one region's heightmap following the README and reports whether step 4's Location
already matched `actor_location_cm`; STATE and D12 updated.
