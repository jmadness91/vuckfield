---
id: 8
title: Complex roofs: segment multi-section buildings by LIDAR before fitting
state: open
labels: [type:feature, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-06
closed:
github:
---
## Problem
Multi-section roofs are fitted as one gable at LIDAR percentiles (19 in region 1, 283 in town-centre).

## Evidence
Courtyard buildings (multipolygon relations, #0002) all fit flat: one ridge cannot wrap a courtyard;
Grants Hill Court (3-storey apartments) is probably pitched.
`manifest.json` `roof_sources.lidar-percentiles`; The Highlands is the reference case.

## Done when
Footprints are split by LIDAR roof planes before fitting; The Highlands has its real roof sections; a test
covers an L-shaped building.
