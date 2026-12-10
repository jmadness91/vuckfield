---
name: add-region
description: Extend the Vuckfield world with a new region (street or area) - define it, build it, review it, hand it to Unreal. Use when the user names a new street, building or area to model.
---
# Add a region

1. **Define** (delegate to `cartographer`): locate the area and its landmarks with Nominatim/OSM, choose a
   BNG bbox that abuts existing regions where adjacent, origin at the bbox centre (rounded to 10 m). Its edges
   go on the surround's 25 m grid first, with a whole number of 2 m terrain cells across each side (check with
   `python -m vuckfield surround` on a scratch world.json), then off buildings (D40): an edge
   off that grid is refused by `python -m vuckfield surround` only when the region joins the world (budletts,
   D32.2: found at the join, cost a rebuild and a changed bbox the owner had approved). Write `regions/<id>.json`
   with landmarks (name + OSM tag), a `start_view`
   (`{"from": <landmark id>, "look_at": <landmark id>}`: where Play starts) and testable acceptance criteria.
   Validate: `cd pipeline && python -m vuckfield regions`.
1a. **Seed CI before any push** (D19): CI builds every region in `regions/` offline, from the `source-data`
   release, so a definition pushed without its data turns main red for every lane (hempstead, 8c61772). Fetch the
   region's data (`python -c "from vuckfield import sources; from vuckfield.region import Region;
   r = Region.load('<id>'); sources.fetch_osm(r); sources.fetch_dtm(r); sources.fetch_dsm(r); sources.fetch_dsm_first(r)"`,
   or a first build), bin the point cloud and crop the aerial photos (2a's tools), then
   `python tools/publish_source_data.py`. Only then push, and check `gh run list` until main is green.
2. **Commit and push** the definition, never before its seed is published (1a).
2a. **Source data the build reads but never downloads**, before the first build (else the first build and its
   Unreal check see OSM's outlines and default roofs, which change later without a new check). Bin the 2020 point
   cloud for it (building outlines are checked against it, D44; needs `laspy[lazrs]`):
   `cd pipeline && python tools/point_classes.py <id>` (also after a bbox change: the build refuses stale point
   classes; without them it warns, and CI fails). Crop the 2009 aerial photos to it (roof materials, D35; needs
   QGIS, on the owner's PC): `python tools/aerial_photos.py <id>` (also after a bbox change: the build refuses a
   stale crop).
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
6. Refresh the CI seed so CI can build the new region (D19; it packs what the build downloaded and step 2a
   made): `cd pipeline && python tools/publish_source_data.py`. Step 1a did this before the first push; do
   it again after a bbox change or a re-crop.
7. Run `handoff`.
