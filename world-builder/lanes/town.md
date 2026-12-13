# Lane: town

Last updated: 2026-12-13
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#156 step 2 (D156.2), session 24: on main as 0aaa571, UNVERIFIED in Unreal.** Water COLOR_0 = flow
  (downstream along the nearest waterway, speed by kind), manifest `files.water.flow`; heights bit-identical; review
  rv156 PASS-WITH-NOTES, fixed; mutants 24/24; Blender preview of `156-water-flow.json` (3 views) as meant: the water
  a little teal under M_Default (COLOR_0 multiplies it until M_Water). Textures write the water UVs (their #156
  step 3, the one `uv_m=` line: review it there); #167 opened (10 reversed pieces).
- **#158 (hedges), session 24: probed, nothing drawn.** Plan on #158 (comment 7679581435): volumes, not strips, from
  the 2020 cloud's vegetation classes re-binned (`town-s24\vegtops158.py`, 5-9 s a region) into a new cache input
  `veg_tops_2020.tif` (tools/point_classes.py; CI seed); pieces 0.8-3.5 m, crown halos out, kept clear as trees are;
  `hedges.glb` + manifest `hedges`. Probes: `hedge158q.py --veg` (numbers, photo sheet, map), `map158.py`. The 2009
  photo covers nursery-lane 3 %: check on new-barn-lane (97 %) and new-town (74 %). Textures change `trees.detect`'s
  `variant` line (`crown_variant`, answered on #158 7679312268: review it in their step-1 commit).
- **#143 (d7aadbb) and #145 (9f90dca, D145.1) QUICK-VERIFIED** in the -Quick on e29ad25 (20:05-20:23, PASS): #143 as
  meant; #145's sub-pixel slits cannot show in a shot, nothing worse.
- **M6 "the lived-in look" (D22.1) comes first now**, ahead of the p3 backlog (coordinator, 17:20): #156, then #158,
  then the #157 review when buildings ask on it. Watch #127, #148, #153, #156, #157, #158.

## Done this session (24, 2026-12-13)
- **#156 step 2, on main as 0aaa571 (D156.2).** `water.flow` / `flow_colours` / `_nearest`; manifest
  `files.water.flow`; tests in test_water.py, test_world.py (seams), `regions.water_vertices`. Gate: build changed
  10.6 min (11 regions), pytest 1,997 passed in 16.2 min. Camera `156-water-flow.json`. Issue #167 opened (profile
  reversal at culverts). #156 told (7680152250), incl. unreal's linear-vs-sRGB question.
- **#158:** probes and the plan (Now). Answered textures' `variant` ask (7679312268). #157: answered buildings
  (kerbside rules, junctions, bends) at 19:24.
- **Scripts** (scratchpad `...\e2f3177e-...\scratchpad\town-s24\`): `cap156.py` (captures a step's inputs),
  `m156*.py`, `rev156.py`, `cmp156.py`, `mut156*.py`, `pv156.sh`; #158: `vegtops158.py`, `hedge158q.py`, `map158.py`,
  `cov158.py` (photo cover). Review files in `scratchpad\rv156\`.
- **Branches:** `wip/town-156` can go (on main); `wip/town-143`, `wip/town-145` too; old ones wait for #118.

## Next
1. **#156:** review textures' `uv_m=` line in their step-3 commit; unreal's M_Water reads COLOR_0 (linear vs sRGB:
   ask on #156 if its decode is off).
2. **#158 (town's part):** `veg_tops_2020.tif` in point_classes.py (+ CI seed), then `hedges.py` on nursery-lane
   (plan on #158), a seam test, camera file; then the tree-context field on textures' `ground.Ground.cover_at`.
3. **#157:** review buildings' kerbside rule (cars.json, Highway Code 243) when they ask there.
4. Then #144 (Buxted Road deck end), #150 (tell textures on #127 first), #43, #134, #32.
- p3 follow-ups of #145: #165 (thin faces still drop after the weld), #166 (paving folds of 1.5-2 m in a cell).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
- An Unreal check of `156-water-flow.json` (0aaa571).
