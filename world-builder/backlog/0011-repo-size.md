---
id: 11
title: Decide how generated outputs are stored before the repo grows
state: closed
labels: [type:decision, area:framework, priority:p2]
milestone:
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
D6 assumed ~3 MB per region; town-centre is 25 MB (terrain.glb 18 MB) and each rebuild adds ~12 MB of
history. A whole town of regions would pass D6's 200 MB threshold quickly.

## Evidence
Reviewer, 2026-12-06. heightmap.png (1.6 MB) holds the same terrain at twice the resolution.

## Done when
A decision is recorded (Git LFS, heightmap-only terrain, or release artifacts) and applied before the
next large region.

## Resolution
Owner chose option 3 (2026-12-06): generated outputs are built locally and never committed (D17).
