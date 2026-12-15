# Lane: buildings

Last updated: 2026-12-15
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#157 D157.6 on main (3203bdd):** a car's wheel plane at its axles (BODIES' half wheelbase and half track, in the
  manifest's bodies); a drive car whose floor (FLOOR_M over the plane) would stand in the drawn ground parks at the
  kerb, read exactly at the drive faces' corners (`DrawnGround.corners`). On #174's tops none is refused in
  nursery-lane. Camera file `157-wheel-points.json`: **UNVERIFIED** (the -Quick at 15:35 carries it, with #174, #171
  and #177). Unreal asked on #157 (7738766877) to read the points from the manifest; TYRE_GROUND_M not yet 0.03.
- **#178 (opened this session):** the blank band under the eaves is #80's one storey a building (1,215 of 3,966
  buildings in 4 regions with a band of 0.75 m or more); options on the issue.
- #153: the re-aimed views (a895c23) were shot in the -Full on 7f5a5d2; unreal's CHECK on Maltmead Cottage's top
  ("reads oddly") is on #153: look first next session.

## Done this session (twenty-sixth buildings session, 2026-12-15)
- **#153's CHECKs** (a895c23): rows per facade wall before and after D153.1 on captured `building_meshes` inputs; 5
  of 6 views had framed walls that kept their rows. 10 views re-aimed ("as given"); answered on #153 (7734449950);
  08's band is #80's compromise, not D153.1: #178.
- **#157 D157.6** (3203bdd, from `wip/buildings-wheels`, deleted). Stopgap first: refuse a drive car whose floor
  would be in the ground, read on a 9 x 5 grid. Review FAIL: the grid kept floors 1.3 and 3.1 cm in; test crests sat
  on grid nodes; nothing tied the wheel points to the importer's tyres. Now the floor is read exactly at the faces'
  corners. A spare spot for a refused car was rejected (the van astride a 6.6-degree twist). #174 landed meanwhile;
  on its tops none is refused, drive tyres -9.1..+2.4 -> -2.6..+2.6 cm. Re-review PASS-WITH-NOTES (exact 3D check
  within 0.7 mm); the gate, ±2 mm threshold, the grid's bound and the van view fixed. Mutation: mine 11/11 and 4/4,
  the reviewer's 35/41 (2 equivalent, 4 fixed).
- Gate: 11 built in 11.6 min (`--jobs 3`), full pytest 2697 passed, 17 skipped (22.5 min) on eaeb7c1.
- Comments: #157 7738766877 (for unreal: the manifest's wheel points, the tyre test's limits, `test_ue_parked.py:474`);
  #100 7738767415 (for textures: (b), the caps read their own crease length, `shared_roofs` keeps main's).
- #182 opened (mutate.py naming the killing tests). Lessons (Buildings): five, two of them seen twice (promote).

## Next
1. #153: Maltmead Cottage's top (unreal's CHECK); then #178 (the band: a rule, or the owner's call).
2. When #100 lands: whether a 2 cm sliver should count to `SHARED_CREASE_M` (town-centre 460624253 / 482736646
   would share a gable), swept over every pair it moves.
3. D157.1's town-wide step: one-way streets, chaining ways (a mouth on the continuing way within 10 m back onto the
   street: Mallard Drive 30318157, Hempstead Lane), seams, `building=yes` houses, mapped driveways (town's stress set:
   99 of 938 vans' floors still in the ground on steep plots, which D157.6 refuses). Then #30, #152 (p3), #154.

Lane venv: `pipeline\.venv\Scripts\python -I`. Docs-only gate: check.py, then `VUCKFIELD_TEST_BUILD=0 python -m
pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly`
(~25-40 s). Blender befores: `--build <dir>` with `<dir>\regions\<id>\`. s26's scratch tools (captures, car placement,
exact floors, stance, camera aiming, mutation specs): `wip/buildings-s26-scripts`, under `wip-scripts/buildings/`.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
- Owner looks call (on #153's cameras): 16 houses fall to storeys of about 2.0 m; five pairs of semis' rows split.
