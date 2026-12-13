# Lane: town

Last updated: 2026-12-13 (session 25, parked at the owner's pause)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#158 hedges: step 1 parked on `wip/town-158` (ee254ef), nothing on main.** point_classes.py writes
  `veg_tops_2020.tif` (`bin_vegetation`, `write_tops(kind="vegetation")`, `sources.VEG_TOPS_FILE` in
  `OPTIONAL_CACHE_FILES`, the seed's NOTICE), tests in test_outlines.py / test_source_data.py (9 pass). Run for all 11
  regions into `scratchpad\town-s25\vt\<region>\` only; shared `data/cache` and the CI seed NOT touched. There 10
  regions' classes and tops came out byte-identical to the cache; **budletts' `point_classes_2020.tif` differs**.
- **#156 step 2 (0aaa571, D156.2) UNVERIFIED** in Unreal; unreal says M_Water gets COLOR_0 linear (7680216211).
- **#143 (d7aadbb), #145 (9f90dca) QUICK-VERIFIED** on e29ad25. M6 (D22.1) first: #158, then its context field.

## Done this session (25, 2026-12-13, ~1 h before the pause)
- **#158: textures' `crown_variant(conifer, radius, height)` agreed** (7680658523): readers checked on c5496d3; their
  contract fixture's `crown_kinds` still has 5 (they refresh it from their gate build). Same comment: the hedges'
  manifest entry for unreal (`files.hedges` = `_export`'s keys + `pieces`, `area_m2`, `material: "M_hedge"`, no
  `collision` key so on; nodes `Hedges_<k>` per 100 m world tile), an ask of unreal (`cameras.py:202`: hedges solid
  in the sight test), and an ask of textures (`SPECS["hedge"]` opaque + `_make("hedge")`, or my stand-in for review).
- **#157: review of buildings' kerb placer, FAIL** (7680668177; reviewer in `scratchpad\rv157\`): fixture lacks
  `cars`; bends read the turn over 10 m not 20 m and miss two-way corners (1,100 m town-wide left open); 10 of 40
  mutants live. Notes: one street per way, junction vs fillet, one-way streets, seam seeds, `HOUSES`. **Answered
  drives: town draws them** from `cars.drives(...)` passed by build.py, a layer of its own in roads.glb (not public).

## Next
1. **#158 hedges** (read #158 for textures' and unreal's answers first). Branch from main, `git cherry-pick ee254ef`.
   Why budletts' classes differ (compare bands) before copying anything; copy only `veg_tops_2020.tif` into
   `data/cache` (a new file there marks every lane's regions stale: do it just before the gate), publish the seed.
   `hedges.py`, the design: window = box + 20 m on the raster's own 0.5 m cells; veg = 2x2 max filter; band
   0.8-3.5 m; halo = dilate(veg > 3.5, 1.5 m disk); OSM `barrier=hedge`: cells within 1.5 m with veg >= 0.5 join;
   off buildings (+0.5 m) and the trees' clear (drawn roads + 0.5 m, street surfaces, decks, water, rail) + 0.2 m;
   2x2 opening; `rasterio.features.shapes`; smooth by buffer(+r, -2r, +r), r 0.35; minus the clear again; drop < 4 m2.
   **Seams:** every step above is local; Douglas-Peucker is not (it reads the whole ring), so clip the outline to the
   region box FIRST, simplify the open pieces (endpoints kept on the seam), polygonize them with the box ring for the
   top (faces whose point lies in P), drop walls whose inside lies past the box. Heights: h = veg in the mask,
   nearest-filled, gaussian 1 cell, bilinear; walls from ground - 0.3 m to ground + h, top `streets.conform(cdt)` at
   ground + h; UV walls (along, up) m, top (e, n). Material: textures' answer or the stand-in. Tests: synthetic
   detection rules, two neighbour regions meeting exactly, real data off street surfaces; camera
   `158-hedges.json`; reviewer (unreal's view); Blender slot; queue.
2. Then the trees' context field on `ground.Ground.cover_at` (on textures' branch c5496d3; on main when they push).
3. #156: textures' `uv_m=` line when posted; then #144, #150, #43, #134, #32; p3 #165, #166, #167.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120.
- An Unreal check of `156-water-flow.json` (0aaa571).
- Answers on #158: textures (the hedge material), unreal (hedges in `cameras.py`'s sight test).
