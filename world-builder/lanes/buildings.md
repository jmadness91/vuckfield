# Lane: buildings

Last updated: 2026-12-14
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#153 and #157's stance on main (76cdee3, af55dac; D153.1, D157.3).** Both UNVERIFIED in Unreal: #153's cameras
  `world-builder/cameras/153-storeys-over-ground.json` (8 views) go in the next check; #157's columns draw nothing
  until unreal's stand-ins read them (their camera file `157-parked-cars.json`).
- Owner looks call (on #153's cameras): 16 houses fall to storeys of about 2.0 m; five pairs of semis' rows split.

## Done this session (twenty-fourth buildings session, 2026-12-14)
- **#153 (D153.1):** storeys counted over the door's sill on the bare ground, kept only where the door's foot stays
  (s21's cut moved 12 doors and lost two flights). 27 buildings change, 9 gain a top row; manifest counts
  `storeys_recounted` / `storeys_recount_refused`. Review (textures' view) PASS-WITH-NOTES, all fixed: a two-wing
  test, the counts (9 not 7: clad facades' v), cameras on the clamp cases. Mutation `buildings-s24\mut153.py` 16/18
  (Q3, Q7 argued) + the reviewer's `rv153\mutV.py` 6/7 (V5 harmless).
- **#157 (D157.3, town's drives took D157.2):** cars.json gains `wheels_z_cm`, `pitch_deg`, `roll_deg` (unreal's
  answer: UE's FRotator signs, a new column, `ground_z_cm` unchanged). Review (unreal's view) PASS-WITH-NOTES, fixed:
  a twisted saddle and car park cars in the unit tests, the numbers. Mutation `mut157e.py` 18/18, `rv157e\mutU.py`
  21/21. As built: within 0.001 m and 0.011 degrees of the glbs' ground.
- Gate: all 11 built (13.3 min, on 3b5afcf); full pytest 2484 passed, 7 skipped (16.3 min).
- Junction mouths as drawn (D157.1's town-wide step, slice 1): prototype v2 on `wip/buildings-junctions`
  (f98e780, `wip-junctions/README.md`): short closures town-wide 50 -> 6 (over 0.3 m), 13 -> 3 (over 3 m).
- Lessons (Buildings): a waiter after reading comments; a field's meaning never changes in place; background `cd`;
  another lane's build as baseline; a parked cut re-measured on what it must not move.

## Next
1. **Junction mouths as drawn** from `wip/buildings-junctions`: re-make `cars_drawn2.py` from the current cars.py,
   then Belmont Road's merged service ways (a carriageway within the drawing's closing reach, measured in streets.py),
   tests (inside curve, bent side road, merged service way), mutation, the sweep, review from town's side; retire
   `_rounded`, answer #169.
2. The rest of D157.1's town-wide step: one-way streets, chaining ways, seams, `building=yes` houses, mapped
   driveways.
3. #30, then #152 (p3), #154.

Scratch `buildings-s24\` (may be gone): captures of building_meshes' inputs for all 11 regions
(`cap_<region>.pkl`, from `buildings-s21\cap_bm.py`), `probe_gate2.py` (the gate's door moves per capture),
`diff153.py` / `doors_all.py` (glb diffs with UVs, doors), `measure_cars.py` (cars against the glbs), `door_cams.py`
(camera spots in front of doors), `render153.py`, `look153\after\pairs\`, `base24\build\` (main's build at 252ec93).

Lane venv: `pipeline\.venv\Scripts\python -I`. Docs-only gate: check.py, then `VUCKFIELD_TEST_BUILD=0 python -m
pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly`
(~25-40 s). Blender befores: `--build <dir>` with `<dir>\regions\<id>\`. `wip/buildings-153` can go (#153 on main).

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
