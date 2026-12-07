# Lane: town

Last updated: 2026-12-07
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources
(shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": grow the world region by region (`add-region`, step 3a joins it to `L_uckfield`); order in D33.
- The railway and Uckfield's platform are drawn (#10, D34); waiting on the Unreal check.
- World today: `nursery-lane`, `new-town`, `town-centre`, `harlands` (Ridgewood east), joined; seams continuous.

## Done this session
- #32: region 4 `harlands` (D33), E 547800-548600 x N 119500-120700, chosen by an Overpass survey of the town
  (densest uncovered area, abuts all three regions). 1a9bfc1 + review fixes 0a79b1e.
  - 928 buildings (one relation, the hospital), 190 road ways, terrain 480,000 tris, water 9,221 (Framfield
    Stream, ponds); landmarks Uckfield Community Hospital (7 buildings on its site), Harlands school, Copper Beech.
  - Landmarks named only on their site draw the buildings on it (`build._landmark_hits`, unit-tested).
  - World walks `nursery-lane-to-harlands` (1371 m, Eastbourne Road seam) and `roundabout-to-harlands` (1507 m,
    Mallard Drive seam): seam gaps 0.0 m. New walks `to-harlands` in nursery-lane and new-town. 4 world viewpoints.
  - 9 new seam tests pass (terrain, buildings, roads x 3 seams); pytest 332 passed, check OK; CI green on 1a9bfc1.
  - CI seed refreshed: `source-data` release, 27.7 MB, 4 regions. Overpass noted in sources.md.
  - Reviewer: PASS-WITH-UNVERIFIED; its findings fixed in 0a79b1e (D33 figures, landmark edge cases, viewpoint).
- #10 railway and platforms (D34): `rail.py` -> `rail.glb` (811e1cd, review fixes 681b12b). town-centre: 7 rail
  ways, 3 rail bridges (the River Uck twice), 895 m2 of platform, 13,212 triangles; sleepered ballast bed and
  platform top on the terrain's own triangles (nothing pokes through); platform within 0.08 m of the DSM except the
  east 50 m (#35); no tree trunk on bed or platform. New textures track, ballast, rail. 7 tests in test_rail.py.
  Reviewer: PASS-WITH-UNVERIFIED on 811e1cd; its findings fixed in 681b12b (minor left: bed approaches to the
  bridges up to ~0.7 m above cut ground under the 0.8 m slab). #10 stays open until the Unreal screenshot.
- Unreal check on 253f1a9 (unreal lane): **PASS** for harlands and the world with it: placed, every harlands walk and
  both new world walks pass. How harlands LOOKS (seams, red hospital and school) is the owner's (STATE.md ask).
- **UNVERIFIED in Unreal**: the railway (811e1cd, 681b12b; not in any run yet). Check: town-centre's `rail` file
  passes the import and material checks (T_track, T_ballast, T_rail, T_render, T_paving); the `station` screenshot
  shows platform and track bed (#10's last check); the bed stays ~20 m over the Uck; the step from the High Street
  footway onto the platform's west end (up to ~0.8 m in places); existing walks still pass.

## Next
1. Close #10 once the unreal lane's `station` screenshot shows platform and track (pipeline side done).
2. #32 region 5 per D33: west of the centre (E 546100-546900, N 120700-122000; West Park, Rocks Park).
3. #35 the platform's east end; seam and edge bugs as regions are added: #20, #28, #27.

## Blocked / waiting on user
- None of its own; the owner's walk (STATE.md, Owner asks) covers this lane's seams and streets.
