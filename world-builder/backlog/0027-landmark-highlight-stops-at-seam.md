---
id: 27
title: A landmark road's red highlight stops at the region seam
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M5
created: 2026-12-06
closed:
github:
---
## Problem
Landmarks are per region: the road New Town is a landmark of `new-town` only, so in the joined world it is
red up to the seam and grey from there on (Ridgewood and town-centre draw the same street as an ordinary
road). It is the one change you can see when walking across a seam; the ground itself has no step.

## Evidence
`unreal/Saved/Vuckfield/screenshots/world/new-town--seam-south.png` and `new-town--seam-north.png`
(2026-12-06, commit 38fe93e).

## Done when
A street reads the same on both sides of every seam: either landmarks that cross a seam are highlighted by
every region they cross (e.g. world-level landmarks in `world.json`), or roads stop being highlighted once
landmarks no longer need finding (owner's call; #0016 changes the colour itself).
