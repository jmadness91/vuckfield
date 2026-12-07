---
id: 29
title: Soft dark smudges on walls near tree crowns
state: open
labels: [type:bug, area:unreal, priority:p3]
milestone: M1
created: 2026-12-07
closed:
github:
---
## Problem
Some walls close to trees show a soft near-black smear (e.g. under a gable's eaves) that does not look like a
leaf shadow. Cause unknown: crown shadows blurred by the virtual shadow map, Lumen screen traces, or ambient
occlusion from the foliage cards.

## Evidence
Reviewer, 2026-12-07: `screenshots/new-town/roundabout.png` at about (1270, 410) and (1780, 470), run of 5c19f8a.

## Done when
A before/after pair from the same viewpoint (crowns hidden vs shown, one level, as in the lighting experiment)
says what casts it; if it is an artefact, it is gone in the screenshots.
