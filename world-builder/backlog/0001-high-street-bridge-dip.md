---
id: 1
title: High Street dips 4.3 m at the River Uck bridge
state: closed
labels: [type:bug, area:pipeline, priority:p1]
milestone: M3
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
The EA DTM has bridges cut out, so roads draped on it dropped into the river bed.

## Evidence
Reviewer: `landmark_high-street-south` vertices at 15.84 m where the DSM deck is 20.16 m (way 403865125).

## Done when
`test_town_centre_high_street_crosses_the_uck_at_deck_level` passes; screenshot `bridge` shows a level road.

## Resolution
7abacf6: `pipeline/vuckfield/bridges.py` decks (19.81 -> 20.01 m over 18.2 m) plus a slab. Verified in UE 5.8.4.
