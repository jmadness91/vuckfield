---
id: 2
title: Buildings mapped as OSM multipolygon relations are missing
state: open
labels: [type:bug, area:pipeline, priority:p1]
milestone: M3
created: 2026-12-06
closed:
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
