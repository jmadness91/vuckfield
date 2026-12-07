---
id: 7
title: Pavements and kerbs alongside roads; tidy road junctions
state: closed
labels: [type:feature, area:pipeline, priority:p2]
milestone: M1
created: 2026-12-06
closed: 2026-12-07
github:
---
## Problem
Roads are flat ribbons on grass; residential streets have pavements and kerbs, and overlapping ribbons
make messy junctions.

## Evidence
Roadmap M1; street-level screenshots (2026-12-06).

## Done when
Residential roads get pavements with a kerb step, junctions are merged polygons, and the street-level
screenshots show them.

## Resolution
Commits d993fe4 (streets.py), 00796d6, cabe74c, 014ecbb; decision D23. Carriageways are one merged surface per
region (junction corners rounded to a 4 m kerb radius); 2 m pavements by class and OSM sidewalk tags, 12 cm kerb
(skirts), paths in the same paved surface; surfaces lie on the terrain's own triangles; pavements run up to shop
fronts and main-road frontages. Seam, bridge, roundabout and sliver tests in tests/test_streets.py,
test_world.py, test_bridges.py. Unreal PASS 2026-12-07; screenshots nursery-lane/nursery-lane.png,
new-town/roundabout.png, world/new-town--seam-south.png, town-centre/high-street-shops.png. Reviewer PASS.
