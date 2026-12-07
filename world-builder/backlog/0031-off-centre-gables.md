---
id: 31
title: Gables whose ridge is off-centre on their outline fit as two wings
state: open
labels: [type:feature, area:pipeline, priority:p3]
milestone: M1
created: 2026-12-07
closed:
github:
---
## Problem
A single gable's ridge is always on the middle of its outline. Where the outline is offset from the roof, or the
roof is asymmetric (a catslide), the fit falls back to two wings, often a pair of lean-tos, with eaves at different
heights; in a few the two halves miss each other at the ridge, a visible step.

## Evidence
Reviewer, 2026-12-07 (run of 79c871e): two lean-tos only on 16 / 22 / 90 complex buildings (median eave difference
~1 m); ridge steps > 0.3 m on 2 / 7 / 16 of them (their high edges on different lines: e.g. 449581732, 429376036).
Earlier example of the pattern: 449273799 (LIDAR shows one clean gable).

## Done when
The single-roof fit includes a gable with its ridge position as a parameter (both eaves level, pitches differ), the
complex-roof fit uses it before splitting, and lean-to pairs on clean LIDAR gables become one roof (a test on
449273799 or a synthetic offset gable).
