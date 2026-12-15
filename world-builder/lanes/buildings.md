# Lane: buildings

Last updated: 2026-12-15
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#183 (from #153's view 08, Maltmead Cottage's flat-topped wall): D183.1 on `wip/buildings-183` (d4d1ede over
  4250feb), NOT pushed; review FAIL.** `roofs._local_offset` reaches 3 m round an outline when its 1 m search finds
  the building only in part, on that search's edge (REACH_COVER 0.9, REACH_FROM 0.5, REACH_GAIN 0.1, and the reach
  must cover 0.9 itself). Maltmead becomes a plain gable. But in rows the reach reads the neighbours: 39 of 80
  reached roofs overlap a touching neighbour's read more than on main (20 by 0.4 or more; 1 on main). Two shops lose
  their shopfronts (French's Fancy Dress, Electric Rose Tattoo); Maximum Diner (#148's one storey) becomes two
  storeys; Cambridge Way 33-39's roofs and walls stop matching (`roof_pairs.touching_mismatched` 0 -> 2, #63);
  The Poplars turns red; the hospital landmark changes. The review and the plan: #183 (comment 7742449041).
  D183.1 is written on the WIP only (not on main; its ID is free).

## Done this session (twenty-seventh buildings session, 2026-12-15)
- #153's CHECK on view 08 diagnosed (#153 comment 7739195138): the cottage's outline stands 2 m north of its building,
  which the outline check passes; read within 1 m the roof fitted as a lean-to and a flat wing at 4.19 m. The cream
  gable is the neighbour's (441743636). Opened #183.
- D183.1 measured: whole-town `roof_report.py fit` before and after (3 runs, ~15 min each), two guards added from
  them (REACH_FROM: 16 houses built since 2020 read older roofs; the reach's own cover: a Budletts barn read its
  conifers). Archive build of all 11 (`--jobs 1`, 40 min beside the -Quick) and 4 rebuilt with the guard; Blender
  previews of 18 views; camera file `183-roofs-read-where-they-stand.json` (10 views; on the WIP). Tests: 4 new or
  changed in test_roofs.py; my mutants 21/21, the reviewer's 34/37 (REACH_GAIN 0.05, REACH_FROM 0.6, a 0.5 m reach
  grid survive). Review FAIL (above).
- #177 (for town, comment 7739167642): the 2 doors 3 cm under a car park read `drawn_ground` (streets only); town
  landed #177 at 3f618d2.
- Lessons (Buildings): seven, among them the lane's first lesson met again (a measure on the building itself cannot
  see a rule reading its neighbour), and `roof_report`'s JSON missing single roofs' heights.

## Next
1. #183: measure a neighbour guard on the reach first (refuse where the footprint at its read overlaps a touching
   neighbour's read by more than ~0.1 above main's; the reviewer's `neighbours.py`), beside "reach only outlines with
   no touching neighbour"; count per building on the built glbs (`glbcmp.py`); render every outlier; then the 11
   regions, re-review, cameras for Cambridge Way 31-39, The Poplars, Ashgrove, Maximum Diner, Electric Rose Tattoo.
   Rebase the WIP onto main first (main has #177 since). Fallback if no guard keeps Maltmead and drops the rows:
   Maltmead through its outline (#43's alignment, town's), and close #183 as that.
2. #178 (the blank band under the eaves: #80's one storey a building; options on the issue).
3. When #100 lands: whether a 2 cm sliver should count to `SHARED_CREASE_M` (town-centre 460624253 / 482736646).
   Then D157.1's town-wide step (one-way streets, chaining ways, seams, `building=yes` houses, mapped driveways),
   #30, #152 (p3), #154.

Lane venv: `pipeline\.venv\Scripts\python -I`. Docs-only gate: check.py, then `VUCKFIELD_TEST_BUILD=0 python -m
pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly`
(~25-40 s). Blender befores: `--build <dir>` with `<dir>\regions\<id>\`. Scratch tools: s26's (captures, car
placement, camera aiming) on `wip/buildings-s26-scripts`; s27's #183 measures (`glb_diff.py`, `one_bld.py`,
`edge_split.py`, `farval.py`, `cent.py`, `mkcams.py`, `montage.py`, `run_one.py`) and the reviewer's (`neighbours.py`,
`glbcmp.py`, `reads.py`, `census.py`) on `wip/buildings-s27-scripts` under `scratch/`. `wip/buildings-183` stays
(the D183.1 work). My worktree's `build/` is stale and budletts there half-rebuilt: `build changed` before any test.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
- Owner looks call (on #153's cameras): 16 houses fall to storeys of about 2.0 m; five pairs of semis' rows split.
