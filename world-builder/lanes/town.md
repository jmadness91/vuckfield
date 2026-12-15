# Lane: town

Last updated: 2026-12-15 (session 30, handoff after #177 landed)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement, hedges (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:town`.

## Now
- On main, **UNVERIFIED** in Unreal: #177 car parks as hard standing (3f618d2, D177.1, `177-car-parks.json`).
- #174 drive tops: **QUICK PASS on 3d87dc9** (pairs `174-drive-tops-3d87dc9`).

## Done this session (30, 2026-12-15)
- **#177 car parks, 3f618d2 (D177.1):**
  - `streets.car_parks` takes the union of the car parks and removes: aisles, drawn paving, buildings, water,
    the railway, drives, hedge cover, and survey triangles over 30 % (`steep`, read `REACH_M` past the edge).
  - `car_park_mesh` (via `_standing`, shared with `drive_mesh`) draws it at ground + 0.03 m, with a 3 cm edging in
    `M_kerb`.
  - The car parks' outlines are densified before the warp. The car parks join `bare`.
  - Textures' dress: the tarmac's photo set and wear (`photos.KINDS`, `textures.FLAT`, `ground.WORN`).
  - Result: 5.46 ha drawn of 7.32 ha. The 22 bay cars rise +3.0 cm.
  - Review rv177: FAIL (my grass test contradicted the rule), then PASS-WITH-NOTES at r2, with the notes fixed.
  - Gate 11/11 in 13.6 min at `--jobs 3`, before the -Quick's launch. Full pytest 2729 passed, 32 skipped (17 + 15
    seam pairs with no car park), run in the check's Unreal step as the turn holder.
  - Opened #184 (troughs, holes and crests under car parks, mine, p3) and #186 (bay lines, textures).
  - Posted on #177 (7741412940) and #157 (7739283006, 7741416385).

## Next
1. **#173 the paving's slivers** (the town-centre grass wedge): plan in the issue; camera file `173-<slug>.json`.
2. Then #167, #144, #150, #43, #134, #32; #180 (short surface runs) when near `paved_by`; #184 (car park troughs).
3. Hedges' look question (#158): from 30 m up, the shrub polygons read as flat-topped blocks.
4. #181 (the survey's parked cars read as hedges in car parks): town's, p3.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120; hedges' look (#158).
- An Unreal check of `177-car-parks.json` (3f618d2).
- WIP branches:
  - `wip/town-177` and `wip/town-177-squashed` are merged: delete them.
  - 13 older `wip/town-*` branches wait on #118.
