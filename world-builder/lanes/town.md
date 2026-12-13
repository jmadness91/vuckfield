# Lane: town

Last updated: 2026-12-13
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#156 step 2 (D156.2), session 24: ready on `wip/town-156`, one commit, NOT on main.** Water COLOR_0 = flow
  (downstream along the nearest waterway, speed by kind), manifest `files.water.flow`; heights bit-identical; review
  rv156 PASS-WITH-NOTES, fixed; mutants 24/24; archive build `scratchpad\...\town-s24\new` (f7912d5, output-identical).
  Left before pushing: the Blender preview (a GPU slot) of `156-water-flow.json`'s 3 views, then the queue: rebase,
  `build changed`, full pytest, push. Textures write the water UVs (their #156 step 3); #167 opened (10 reversed pieces).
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
1. **#156:** the flowing River Uck: `water.py` writes each vertex's flow direction (along its line, downhill) and
   speed (from the fitted level's fall) into COLOR_0 of the water meshes; keeps D43/D51. Textures give the normal
   map, unreal the material (its SLW spike first); the data step is testable on the glbs. Report:
   `world-builder/memory/research/2026-12-13-foliage-water-cars.md`.
2. **#158 (town's part):** hedges and shrubs as card meshes from OSM `barrier=hedge` plus LIDAR strips
   (nursery-lane first); textures do the leaves. Agree the split on #158 first.
3. **#157:** review buildings' kerbside rule (cars.json, Highway Code 243) when they ask there.
4. Then #144 (Buxted Road deck end), #150 (tell textures on #127 first), #43, #134, #32.
- p3 follow-ups of #145: #165 (thin faces still drop after the weld), #166 (paving folds of 1.5-2 m in a cell).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
- An Unreal check of `143-road-edge-skirts.json` and `145-street-slits.json`.
