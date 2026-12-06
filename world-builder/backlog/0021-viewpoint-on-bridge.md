---
id: 21
title: A street viewpoint on a bridge would put the camera under the deck
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone:
created: 2026-12-06
closed:
github:
---
## Problem
`viewpoints.resolve` sets eye height from the terrain, not the road, so a viewpoint snapped onto a bridge
deck would sit below it. No current viewpoint is on a deck.

## Done when
Street viewpoints take their ground from the road surface they snap to (decks included), with a test.
