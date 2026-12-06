---
id: 6
title: Walk the town: first-person character with an automated walk test
state: open
labels: [type:feature, area:unreal, priority:p1]
milestone: M2
created: 2026-12-06
closed:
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
