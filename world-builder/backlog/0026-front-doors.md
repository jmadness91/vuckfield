---
id: 26
title: Houses have no front doors
state: closed
labels: [type:feature, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-06
closed: 2026-12-07
github:
---
## Problem
Facades have windows in every bay (#0009) but no doors, and shops show a shopfront on every wall, not just
the street side.

## Done when
Each house has a front door in the ground-floor bay of its street-facing wall (the wall nearest a road),
shopfronts are only on walls facing a street, and screenshots show both.

## Resolution
Commits 18932b0, 014ecbb, 7a1b6bd; decision D24. A door on the front wall of 367/368, 593/596 and 1838/1842 houses
(nearest public road straight in front, else any road, else path, else the wall turned to the nearest road),
in the middle of a ground-storey bay, storeys counted from the ground at the front; no corner T-junctions.
Shopfronts only on walls facing a street. Tests in tests/test_facades.py. Unreal PASS 2026-12-07; doors and
street-side shopfronts in town-centre/high-street-shops.png. Reviewer PASS after two rounds.
