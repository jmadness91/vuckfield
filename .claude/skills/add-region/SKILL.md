---
name: add-region
description: Extend the Vuckfield world with a new region (street or area) - define it, build it, review it, hand it to Unreal. Use when the user names a new street, building or area to model.
---
# Add a region

1. **Define** (delegate to `cartographer`): locate the area and its landmarks with Nominatim/OSM, choose a
   BNG bbox on whole metres that abuts existing regions where adjacent, origin at the bbox centre (rounded
   to 10 m), and write `regions/<id>.json` with landmarks (name + OSM tag), a `start_view`
   (`{"from": <landmark id>, "look_at": <landmark id>}`: where Play starts) and testable acceptance criteria.
   Validate: `cd pipeline && python -m vuckfield regions`.
2. **Commit and push** the definition.
3. **Build**: run the `build-region` skill for `<id>`.
3a. **Join the world** (D20) if it abuts an existing region: add `<id>` to `world.json` `regions` *before*
   building, so its OSM shift blends with its neighbours' (D22), and rebuild the neighbours too (`build all`).
   Add a walk in each neighbour's JSON and in the new region's whose end/start lies exactly on the shared bbox
   edge, beside the road that crosses it (a walk ending on the edge ends where its road crosses it), chain them
   in a `world.json` walk, and add seam viewpoints. Then `python -m vuckfield world` (legs must meet within
   5 cm in 3D) and `python -m pytest -q tests/test_world.py`: the seam tests are generated from `world.json`
   and fail on a terrain step, a building drawn twice or dropped (D21), or a road that does not carry on
   across the seam at the same height (D22).
4. **Review** (delegate to `reviewer`) against the region's acceptance criteria.
5. **Unreal**: the Vuckfield menu picks up the new region automatically at editor start. On the owner's PC run
   `unreal/Scripts/build_headless.ps1` (D11; all regions, so the joined world `L_uckfield` and its walks run too)
   and fix any FAIL. Then give the user the visual
   checks; mark how it looks UNVERIFIED-IN-UE in your lane file (`world-builder/lanes/<lane>.md`) until they confirm.
6. Crop the 2009 aerial photos to the region (roof materials, D35; needs QGIS, on the owner's PC):
   `cd pipeline && python tools/aerial_photos.py <id>` (also after a bbox change: the build refuses a stale crop).
   Bin the 2020 point cloud for it (building outlines are checked against it, D44; needs `laspy[lazrs]`):
   `python tools/point_classes.py <id>` (also after a bbox change: the build refuses stale point classes).
   Then refresh the CI seed so CI can build the new region (D19): `python tools/publish_source_data.py`.
7. Run `handoff`.
