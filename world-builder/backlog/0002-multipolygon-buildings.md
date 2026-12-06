---
id: 2
title: Buildings mapped as OSM multipolygon relations are missing
state: closed
labels: [type:bug, area:pipeline, priority:p1]
milestone: M3
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
`osm.py` reads ways only. Buildings mapped as multipolygon relations (outer ways carry no `building` tag)
are never extruded.

## Evidence
town-centre: 3 missing, 9,012 m^2: Uckfield College Main Building (r20222542), Grants Hill Court
(r20222543), school (r6211640). LIDAR confirms all three (reviewer, 2026-12-06).

## Done when
All three appear in `buildings.glb` with LIDAR heights; town-centre's "every OSM building ... including
multipolygon-relation buildings" criterion passes; a unit test covers a relation with an inner hole.

## Resolution
`osm.py` reads building multipolygon relations (outer rings joined across ways, inner rings as holes; a
relation supersedes an outer way also tagged as a building). town-centre: 1981 -> 1984 buildings, all three
with LIDAR heights and open courtyards; UE 5.8.4 PASS, screenshot `college`. Courtyard roofs fit flat (#0008).
