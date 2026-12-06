---
id: 23
title: Water mapped as OSM multipolygon relations is not read
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
`water.py` reads water areas from ways only; lakes and wide rivers are often multipolygon relations
(`natural=water`). None in the current regions, but there will be elsewhere in Uckfield.

## Done when
Relation water areas (outer rings with inner islands) are drawn, like relation buildings (#0002), with a test.
