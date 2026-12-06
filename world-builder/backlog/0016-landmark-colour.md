---
id: 16
title: Landmark red renders salmon in sunlight
state: open
labels: [type:bug, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
`COLOURS["landmark"]` (0.75, 0.18, 0.12) is treated as linear, so it looks pale salmon, not red.

## Evidence
Screenshots `high-street-mid`, `bridge` (2026-12-06).

## Done when
Landmarks read as clearly red in screenshots (colour converted from sRGB, or a deliberate new value).
