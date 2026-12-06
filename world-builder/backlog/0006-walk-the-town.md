---
id: 6
title: Walk the town: first-person character with an automated walk test
state: closed
labels: [type:feature, area:unreal, priority:p1]
milestone: M2
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
Play spawns a flying camera. The world cannot be walked yet, which is the brief's biggest risk
("never getting anything walking around").

## Evidence
Collision is now right (D13; ground check passes at every street viewpoint), so the groundwork is done.

## Done when
Play spawns a walking first-person character at the region's start_view, and an automated in-editor test
walks a route along each region's main street (Nursery Lane -> The Highlands; station -> London Road)
without falling through or getting stuck. Roadmap M2 exit test.

## Resolution
Generated walker (D16) spawns on the road at player_start; WASD/mouse/Space/Shift. Automated Play-in-Editor
walks: Nursery Lane -> The Highlands 508/511 m at walking pace, High Street 1013/1016 m over the bridge;
both PASS (`build_headless.ps1`). Roadmap M2 exit test ticked.
