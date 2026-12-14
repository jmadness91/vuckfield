# Lane: buildings

Last updated: 2026-12-14
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#157 D157.5 on main (f8d9069):** kerbs closed 10 m past a junction's mouth as the carriageway is drawn
  (`Streets.roads_near`), the fillet's model retired. No car moves in nursery-lane, so no camera file. #153 (D153.1,
  76cdee3) and #157's stance (D157.3, af55dac) are still UNVERIFIED (landed after f9847c4's -Quick): the pause's
  -Full, after this push, shoots `153-storeys-over-ground.json` and `157-parked-cars.json`.
- **Parked:** the wheel points (D157.6) on `wip/buildings-wheels`: BODIES carry half wheelbase and half track, the
  manifest publishes them, `stance` samples there. Ready but for floors: the van's front overhang 0.108 m in the
  ground against unreal's 0.10 m test (#157, 08:04 comment); town found the cause and fixes it in #174.
- Owner looks call (on #153's cameras): 16 houses fall to storeys of about 2.0 m; five pairs of semis' rows split.

## Done this session (twenty-fifth buildings session, 2026-12-14)
- **#157 (D157.5):** `_departures` reads where drawn tarmac runs on past each kerb (0.02 m out, every 0.05 m);
  `_mouths` keeps the stretches whose tarmac, less the street's own surface and the continuing way's, joins another
  carriageway within JOIN_M (2 FILLET_M); closed JUNCTION_M past, a narrow street's far kerb opposite only. Sweep
  (every residential junction node, driveways drawn): short over 0.3 m 51 -> 9 (3 kink slivers, 6 far kerbs drawn on
  past the stretch opposite), over 3 m 15 -> 1, open 4 -> 0, split carriageways open 3 -> 0. Review (town's view,
  rv157j) FAIL (an unrecorded far-kerb extension, JOIN_M unpinned, a kink joined through the continuing way), fixed;
  delta PASS-WITH-NOTES (the decision's numbers, fixed). Mutation `buildings-s25\mutjd.py` 157/169 (the old drive
  mutants X1 G5 G7 V1 V2 V5 survive on main's code too, `mutdrv.log`; X1 G5 G7 argued in s23's `mut157d.py`),
  `mutjd2.py` 41/47 (six argued, accepted), the reviewer's `rv157j\mut_tv2.py` 1/4 (three low).
- #157 answered: unreal's wheel points agreed, then parked on measurement (lesson); the smoke walks: town to move the
  walk lines rather than cars avoid them. #169: the coupling gone (comment), JOIN_M follows the closing's reach.
- Gate: all 11 built (9.5 min, on 7290a16), full pytest 2650 passed, 17 skipped (15.2 min); pushed as f8d9069
  after a docs-only rebase (town's handoff). Comments: #157 7694221164 (landed; wheel points wait on #174), #169
  7694220719 (the coupling gone; JOIN_M must stay the closing's widest gap).
- Lessons (Buildings): eight, from measuring a proposal before agreeing to it to handing back STATUS waiting.

## Next
1. The wheel points (D157.6) from `wip/buildings-wheels` once town's #174 lands (the pavements' grading drops the
   drawn ground 0.35-0.52 m for a cell behind the pavement, then climbs 22-38 %: the drives' kinks; #157 7692928936);
   re-measure with `measure_stance.py` on a fresh capture. Stopgap if #174 waits: refuse drive spots whose floor
   points are in the ground (option 3).
2. The rest of D157.1's town-wide step: one-way streets, chaining ways (also carries a mouth on the continuing way
   within 10 m back onto the street: Mallard Drive 30318157, Hempstead Lane), seams, `building=yes` houses, mapped
   driveways.
3. #30, then #152 (p3), #154.

Scratch `buildings-s25\` (may be gone): `sweep2.py` (every residential junction node, driveways drawn; `sweep_cmp.py`
compares two JSONs), `dbg_kerb.py <module> <e> <n> <wayid> <png>` (a kerb's closures over the drawing),
`cap_cars2.py` / `capcars_nl.pkl` (nursery-lane's `cars.place` inputs), `cmp_place.py` (cars alike?),
`measure_stance.py` (tyres and floors against the drawn ground), `mutjd.py`, `mutjd2.py`, `probe_new.py`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Docs-only gate: check.py, then `VUCKFIELD_TEST_BUILD=0 python -m
pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly`
(~25-40 s). Blender befores: `--build <dir>` with `<dir>\regions\<id>\`. `wip/buildings-junctions` stays (D157.5
cites its prototype v2); `wip/buildings-wheels` holds D157.6.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
