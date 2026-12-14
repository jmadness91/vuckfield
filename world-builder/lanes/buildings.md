# Lane: buildings

Last updated: 2026-12-14
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#157 first slice on main (c1f122e, D157.1).** Waiting on unreal's answer on #157: pitch/roll sign conventions
  (my proposal there). Town has the `drives=` interface for its hard-standing step.

## Done this session (twenty-third buildings session, 2026-12-14)
- **#157 pushed: c1f122e** (`cars.py`, `test_cars.py` 76 tests, `build.py`, `meshes.building_meshes(doors=)`,
  `osm.read_points`; fixture's `cars` key; D157.1). The importer ignores `cars.json`, so nothing is drawn yet: no
  camera file, UNVERIFIED in Unreal. nursery-lane: 11 households want 17 cars; 12 on 9 drives (17 spots), 3 at the
  kerb, 2 unplaced; 22 in 36 bays. Other regions: `count` 0.
  - Reviewed as town three times: FAIL (221eec7), then PASS-WITH-NOTES twice; every note fixed before the push.
  - This session's rules: bends by tangents 20 m apart, every metre, a metre's margin; junctions closed 10 m past the
    mouth as `_fillet` rounds it (`_rounded`: 4 / tan(a / 2), each corner off its own branch, 16 m disk); each drive
    one slab (hull of the spots side by side, closed at 0.25 m) down to the street's surfaces.
  - Mutation: `buildings-s23\mut157d.py` (every earlier spec merged): 107 of 119, then the re-aims and new tests;
    survivors argued in its docstring (X1, W2-W5, G5, G7).
  - Gate: all 11 built (12.2 min); glbs identical to main's (nursery-lane vs unreal's main build; forge-rise and
    new-barn-lane vs an archive build of main; the rest vs b9248b8's, only #158's crowns differ). Full pytest 2353
    passed (15.5 min).
- **D108.12: render_glb `--camera-level world|<region>`** (9ba04ff): refuses `--camera` with several `--region`s
  unless the frame is named; each viewpoint read in its own region's frame (was 632 m off). Tests in
  `test_render_glb.py`.
- **#169 (town):** `_fillet` drops fillets at some bearings; commented that `cars._rounded` copies its disk (asked
  town to name it).
- Posted on #157: cars.json on main for unreal, the pitch/roll proposal, town's findings answered, the drives
  interface and its build-order caveat.
- Lessons (Buildings): review findings ticked one by one; grid margins off the grid; a reviewer's own spec; a model
  of another lane's drawing; `#` subjects lost to an editor; a baseline's hash per region; unique mutant names.

## Next
1. **#157 follow-ups.** Read #157 for unreal's answer, then push `pitch_deg` (nose up +) and `roll_deg` (left side up
   +) from `steps.DrawnGround` at the four wheel points (0.8 of length and width); queue, gate, review. Answer town on
   #157 about wiring `drives=`. Town-wide step later (D157.1's list): read junction mouths off `plan.roads_near` (the
   reviewer's sweep and a candidate inside-curve fix: `buildings-s23\review3\sweep.py`, `cars_fix.py`), one-way
   streets, chaining ways, seams, `building=yes` houses, mapped driveways.
2. **#153 (p3):** port `wip/buildings-153` (0cff76a), spec `buildings-s21\mut153.py`, review, queue, push.
3. #30, then #152 (p3), #154.

Scratch `buildings-s23\` (may be gone): `run_cars.py` and `cmp_place.py <cap> <cars.py>` (re-run the placer on
`buildings-s22\cap_nl.pkl` in 0.5 s), `front_gap.py`, `drives_cap.py`, `probe_bent.py`, `probe_seam.py`,
`cmp_all.py` / `cmp_some.py` (builds by region), `build_copy.py <copy> <region>` (a copy's own vuckfield asserted),
`mut157d.py`, `review3\` (the last review: sweep, fix candidate, specs).

Lane venv: `pipeline\.venv\Scripts\python -I`. Docs-only gate: check.py, then `VUCKFIELD_TEST_BUILD=0 python -m
pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly`
(~25-40 s). Blender befores: `--build <dir>` with `<dir>\regions\<id>\`. `wip/buildings-153` stays until #153 is on
main.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
