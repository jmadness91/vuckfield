---
id: 4
title: Tall thin grey building east of the High Street bridge looks wrong
state: closed
labels: [type:bug, area:pipeline, priority:p2]
milestone: M3
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
A narrow tower-like building stands just east of the bridge, much taller than its neighbours;
it may be a bad LIDAR height fit or a real tall structure (not yet checked against imagery).

## Evidence
Screenshot `town-centre/bridge-side`, right of centre (2026-12-06).

## Done when
The OSM way is identified, its LIDAR height fit explained, and it is either fixed in the pipeline (with a
test) or confirmed real.

## Resolution
Explained, not a bug: way 461934043/461934044 (next to 80 High Street, by the bridge) is a 2.4 x 6.3 m
footprint where the LIDAR shows a solid structure 6.3 m tall over the whole outline (5% penetrable, so not
canopy). Most likely a tall narrow part of the adjoining building mapped separately in OSM. The owner can
confirm on the ground.
