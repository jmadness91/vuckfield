# Lane: town

Last updated: 2026-12-13
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#156 step 2 (D156.2), session 24: on main with this file, UNVERIFIED in Unreal.** Water COLOR_0 = flow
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
- **#143 (d7aadbb) and #145 (9f90dca, D145.1) are on main, UNVERIFIED in Unreal.** Cameras:
  `143-road-edge-skirts.json` (3 views), `145-street-slits.json` (6: three places, from 3.5 m and 0.7 m).
  #97 and #147 were QUICK-VERIFIED in d844023's -Quick on 31b95c1.
- **M6 "the lived-in look" (D22.1) comes first now**, ahead of the p3 backlog (coordinator, 17:20): #156, then #158,
  then the #157 review when buildings ask on it. Watch #127, #148, #153, #156, #157, #158.

## Done this session (23, 2026-12-13)
- **#143, on main as d7aadbb, issue closed.** `_top` merges each top and drops the faces left with no area
  (`streets._whole`, `_merged`); paved_meshes merges its pieces through the same `_merged`. 12 tarmac skirt quads
  (10.7 m) and 8 landmark ones (5.2 m) restored, tops unchanged. Review rv143 PASS-WITH-NOTES, fixed. Gate: build
  12.7 min, pytest 1,823 passed (19 min beside two lanes' builds).
- **#145, on main as 9f90dca (D145.1).** Street tops cut by GEOS constrained Delaunay (`_cdt`, `conform(cdt=True)`),
  then each cluster of vertices under 2 mm apart welded over the whole top (`_welded`: the region's edge pinned,
  then cell lines, then least x/y; a turned face undoes its weld); paved_meshes' rim judged within the weld's reach.
  Holes over 0.1 mm in the street tops 1,805 (3.5 km) -> 372 (0.71 km). Paving heights change where they are not
  planar in a terrain triangle (at most 0.32 m on a fold at nursery-lane 547539/119636); doors follow by up to
  15.5 mm (new-barn-lane 547343/119536). Review rv145 PASS-WITH-NOTES, fixed or recorded. Mutants 21/21.
- **Answers:** #127: textures draw step 4's markings in a module of their own; I reviewed it (PASS, three notes:
  conform with cdt=True, rebase onto 9f90dca before measuring, a wholly-inside chain's phase). #148: buildings may
  reword `trades`' comment and the test docstring. #158: the split agreed (crown prototypes textures', context a
  `trees.json` field of mine on their land-cover function, hedges in their own `hedges.glb`).
- **Issues opened:** #164 (mutate.py timeout, framework), #165 (thin faces after the weld), #166 (paving folds).
- **Scripts** (scratchpad `...\e2f3177e-...\scratchpad\town-s23\`): `unhung145.py` (bare top edges and lone
  skirts), `kerblen145.py` (skirt length per material, missing ones by place), `cmp145.py` (files, heights on the
  nearest layer, uncovered points), `cmpb145.py` (buildings.glb moves, manifests), `bury145.py`, `newbare145.py`,
  `near145.py` / `dump145.py` (one place), `mut145*.py`; the review's in `scratchpad\rv145\` (`holes145.py`).
- **Branches:** `wip/town-143`, `wip/town-145` can go (on main); old ones wait for #118.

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
- An Unreal check of `143-road-edge-skirts.json` and `145-street-slits.json`.
