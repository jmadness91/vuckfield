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
3a. **Join the world** (D20) if it abuts an existing region: add `<id>` to `world.json` `regions`; add a walk in
   each neighbour's JSON and in the new region's that ends/starts at the same seam point (snap both to the same
   road, on the shared bbox edge), chain them in a `world.json` walk, and add seam viewpoints. Then
   `python -m vuckfield world` and `python -m pytest -q tests/test_world.py`: the seam tests are generated from
   `world.json` and fail on a terrain step or a building drawn twice or dropped (D21).
4. **Review** (delegate to `reviewer`) against the region's acceptance criteria.
5. **Unreal**: the Vuckfield menu picks up the new region automatically at editor start. On the owner's PC run
   `unreal/Scripts/build_headless.ps1` (D11; all regions, so the joined world `L_uckfield` and its walks run too)
   and fix any FAIL. Then give the user the visual
   checks; mark how it looks UNVERIFIED-IN-UE in `STATE.md` until they confirm.
6. Refresh the CI seed so CI can build the new region (D19): `cd pipeline && python tools/publish_source_data.py`.
7. Run `handoff`.
