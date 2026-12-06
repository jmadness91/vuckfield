---
id: 25
title: Run the real-data tests in CI by seeding it with the source data
state: closed
labels: [type:chore, area:framework, priority:p3]
milestone:
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
CI cannot build regions (D17): the Environment Agency answers GitHub's runners with HTTP 429 even after
6 retries with backoff (2.5 min). So 8 real-data tests (bridge deck, relation buildings, walk routes, trees,
water, roads above terrain, fixture freshness, roof fits) only run locally and in the Unreal automation.

## Evidence
CI runs 47684446337 and 47684624854 (2026-12-06): 429 on the first EA request, and still after backoff.

## Done when
CI builds both regions from a seeded copy of `data/cache` (43 MB: OSM + three 1 m LIDAR rasters per region;
OGL and ODbL allow redistribution with attribution), e.g. a GitHub release asset that CI downloads when
`actions/cache` misses, refreshed by a script when region definitions change; real-data tests pass in CI.
Needs the owner's OK: it publishes the source data as a public download.

## Resolution
Owner approved (2026-12-06). `source-data` release (14.5 MB) + CI restore and offline build (D19).
