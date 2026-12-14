# Lane: town

Last updated: 2026-12-14 (session 26, handoff after #158's hedges landed)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement, hedges (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:town`.

## Now
- **#158 hedges on main as da718b9 (D158.2), UNVERIFIED** in Unreal: camera file `158-hedges.json` (4 cameras, all
  placed as given by main's hedge-aware `cameras.py`, be18542). Every region has `hedges.glb` (`files.hedges`).
- Main is PASS up to 2b2437b (-Full): #156 step 2 (0aaa571), #143 and #145 are in it.

## Done this session (26, 2026-12-14)
- **#158 hedges, da718b9 (D158.2):** `hedges.py` (new), the input `veg_tops_2020.tif` (step 1, point_classes.py) in
  all 11 regions' shared cache and the CI seed (republished, 165.3 MB), `files.hedges` in build.py, M_hedge's
  stand-in in textures.py (agreed with textures). World: 1.91 M triangles (+24 %), ~87 MB, 821 meshes; nursery-lane
  776 pieces, 1.08 ha, 97k. Seams: owner-read rasters, each region cuts its neighbours' pieces (`beyond`), all 20
  pairs meet (built test over every pair). Gate: 11 of 11 built in 13.3 min, 2389 passed in 17 min, then unreal's
  2f324e3 landed in the turn: rebased, its 3 test files + hedges + pipeline re-run (298 passed). Review: FAIL (B1: the
  seam test told walls by their normal), then PASS-WITH-NOTES (notes fixed: walls' tiles tested, 4/4 mutants killed).
  Comment 7688624639 (numbers, unreal's camera notes, 3 drive cars partly in hedges). Preview pairs:
  `scratchpad\town-s26\render\after2\pairs\{front-hedges,garden-hedges-above,seam-hedge,seam-hedge-south}.jpg`.
- **#170 filed:** hedges on 25 front steps, in front of ~317 doors, gates closed (gaps under ~1 m).
- Asked on #158: sawmill-901 (`59-sawmill-close.json`) has its eye in a hedge and is moved by `cameras.py`, so its
  pair is not like for like: unreal's or buildings' call.

## Next
1. **#157 drives** (before the context field: 3 of Nursery Lane's 12 drive cars stand partly in a hedge, 0.35-2.5
   m^2, until drives are drawn and kept clear). `cars.drives(...) -> list[Polygon]` (BNG; buildings' function, ask
   on #157 if not there) passed by build.py to the street meshes: a layer of its own in roads.glb, private ground
   (not public, not footway: doors and kerbs do not read it as street); trunks and hedges keep off it (`clear`).
   Textures pick the material. Measure with `scratchpad\town-s26\carhedge.py build` (cars in hedges: 0 wanted).
2. **#158 the trees' context field** in `trees.json`, on `ground.Ground.cover_at(e, n)` (on main): street (within a
   few m of a carriageway or pavement edge, from the plan), riverside (near `water.outline`), woods (a dense canopy
   cluster), garden (cover inside a house's plot); measure the shares per region before choosing distances; textures
   build the context prototypes on it (their step 2).
3. From the -Full on 2b2437b: budletts' village hall flags end on a diagonal across the footway at the hall's corner
   (#147's trade flags: end them square to the kerb); a grass wedge at a side road's corner where the fill meets the
   footway (`148-trade-shopfronts-e29ad25` view 05). Then #167, #144, #150, #43, #134, #32.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120.
- An Unreal check of `158-hedges.json` (da718b9); the owner's look at the hedges (back gardens fill with shrubs).
- wip branches: the hedges' three (merged in da718b9) deleted; the 13 older `wip/town-*` wait on #118.
