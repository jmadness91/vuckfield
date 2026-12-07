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
Footprints are split into wings chosen by their fit to the LIDAR (owner-accepted wording, D29; was "split by LIDAR
roof planes before fitting"); The Highlands has its real roof sections; a test covers an L-shaped building.

## Progress (2026-12-07)
Built: roofs no single shape fits are fitted as wings (D27, D28; `pipeline/vuckfield/wings.py`): 107 / 204 / 796
buildings in nursery-lane / new-town / town-centre; lean-to roofs added as a shape. Tests cover an L plan, a cross
gable, a lower extension, lean-tos, rotated outlines and every complex roof of region 1 (`tests/test_wings.py`).
Reviewer: FAIL (walls drawn three times on real outlines, shopfronts and doors lost), then PASS after fixes.
Not met as written, owner to decide:
- "split by LIDAR roof planes": prototyped (roof planes by slope direction), rejected as fragile at 1 m (D27); the
  split is chosen by the LIDAR fit instead. Proposed wording: "footprints are split into wings chosen by their fit
  to the LIDAR".
- "The Highlands has its real roof sections": it now has a hipped main range along its length and a front cross
  gable; the second front gable and the dormers are missing (the 1 m LIDAR cannot place them, #0030), and a flat
  roof at eave height covers 35 % of the footprint, mostly where its oversized outline (#0018) or lower parts are.
  Owner to compare with the pub.

## Owner (2026-12-07)
Accepted the wings wording (D29); met. The L-plan test is met. The Highlands: the owner cannot judge it yet and
asked for more work; it is the one open criterion, to be worked on with the point cloud and aerial photos (#0030).

## Progress (2026-12-07, later)
More work on The Highlands as the owner asked (D30): LIDAR profiles show its front is two gables side by side that
stop at the main ridge; the fit now draws a main range plus those two front gables (was one wide gable through the
house). Unreal PASS on 2c6c6a2; screenshot pair sent to the owner. Still missing: dormers (too small for the data).
