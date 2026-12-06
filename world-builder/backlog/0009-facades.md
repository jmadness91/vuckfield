---
id: 9
title: Buildings are blank boxes: no windows, doors or shopfronts
state: closed
labels: [type:feature, area:pipeline, area:unreal, priority:p2]
milestone: M1
created: 2026-12-06
closed: 2026-12-06
github:
---
## Problem
Walls are plain brick or render, so even correctly sized buildings do not read as houses or shops.

## Evidence
Street-level screenshots (2026-12-06).

## Done when
Walls carry window/door detail at storey spacing (texture or trim), shopfront treatment on High Street
ground floors, verified in screenshots.

## Resolution
Facade textures (window per 3 m bay, whole storeys fitted under the eaves; brick lintels, stone sills)
on every wall below the eaves; plain gable triangles above; no windows on garages, sheds, warehouses or walls
under 1.5 m. 129 shops in town-centre (OSM shop tags, or a shop/cafe/pub/bank point inside) get a shopfront
ground floor with a coloured fascia. Doors are not drawn yet (#0026). UE 5.8.4 PASS; screenshots
`high-street-shops`, `nursery-lane`. Found on the way: Interchange names textures by image index, so adding
images re-pointed materials at the wrong textures; glb images are now named after their materials, imports go
to content-hash folders, and the in-editor check requires material M_x to show texture T_x.
