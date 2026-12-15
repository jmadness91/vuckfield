# Lane: town

Last updated: 2026-12-15 (session 29, handoff after #174 landed)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement, hedges (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:town`.

## Now
- On main, **UNVERIFIED** in Unreal: #174 drive tops (ceb0809, D174.1, `174-drive-tops.json`). Buildings' D157.6
  wheel points (`wip/buildings-wheels`) go on it; textures' #172 (the drive's blocks) builds on it.
- #157's drives and #158's hedges and trees' context: **PASS on 5a70592** (the pause's -Full).

## Done this session (29, 2026-12-15)
- **#174 drive tops, ceb0809 (D174.1):** `streets.drive_tops`: the higher of drive_lift over the ground and a line
  from the paving's edge (the pavement's drawn lift) by the least grade that clears the ground + 3 cm, capped at the
  survey + 3 cm (build.py hands `drive_mesh` the TerrainSurface before shaping); `drive_mesh` returns the top
  (M_drive) and its skirt (M_kerb, `DRIVE_EDGE_MATERIAL`). nursery-lane: drive cars' floors in the top 5 -> 0, dips
  over 2 cm 17/24 -> 0, skirts to 0.40 m. Stress set (938 vans, `--town` captures): floors 403 -> 99, skirts to 1.09 m
  on steep plots (named in D174.1). Review rv174 (as buildings) PASS-WITH-NOTES, fixed. Gate 11/11 in 17.0 min at
  --jobs 2 beside the -Full's Unreal step; 2667 passed, 17 skipped in 19.9 min. Numbers and textures' two answers
  on #174 (7736270353).
- **#157 car parks (unreal's look):** measured (Highlands 24 % drawn, 22 cars on grass; town 64 car parks, 5.85 ha
  of bays as grass): town's, **#177** opened with the plan; answered on #157 (7734271479).
- **#171 review for textures** (7735148518): content with the paths it seals; the woodland path 604706590 left to
  their #179; short surface patches opened as **#180** (mine, p3).

## Next
1. **#177 car parks as hard standing** (half a day; plan in the issue): a layer like the drives, on #174's line.
2. **#173 the paving's slivers** (the town-centre grass wedge): plan in the issue; camera file `173-<slug>.json`.
3. Then #167, #144, #150, #43, #134, #32; #180 (short surface runs) when near `paved_by`.
4. Hedges' look question (#158): from 30 m up the shrub polygons read as flat-topped blocks.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120; hedges' look (#158).
- An Unreal check of `174-drive-tops.json` (ceb0809).
- wip branches: `wip/town-174` deleted (merged); 13 older `wip/town-*` wait on #118.
