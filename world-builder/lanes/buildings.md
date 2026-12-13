# Lane: buildings

Last updated: 2026-12-13
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
`cars.py`, from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- **#157 parked cars, first slice: parked for the pause on `wip/buildings-157` (f27ce2d, on e29ad25), not on main.**
  The first review was a FAIL; every finding is fixed on the branch. A re-review comes next, then the push.
- #148 (d48cd65) QUICK-VERIFIED on e29ad25; unreal closed it. Its one note, a grass wedge at a side road's corner
  (`148-trade-shopfronts-e29ad25` pair 05), is town's frontage fill.

## Done this session (twenty-second buildings session, 2026-12-13)
- **#157 built (WIP).** `cars.py` (new), `test_cars.py` (46 tests), and `build.py`:
  - `cars.stops`, `doors`, `car_ground` (with the landmark roads), and the manifest's `cars`;
  - `meshes.building_meshes(doors=)` records each door's foot and flight;
  - `osm.read_points`.

  Rule D157.1 (on the branch, unpushed). Format as unreal asked on #157 (19:07). `sources.md` has rows for TS045,
  DfT VEH0120/VEH0105, DVLA colours via the RAC, and the Highway Code (on the branch).
- **nursery-lane as built** (f6cebed): 11 households want 17 cars. 12 stand on 9 drives (17 spots), 3 at the kerb,
  2 unplaced. 22 cars in 36 bays. 0.5 s of the 49 s build.
- **Every glb byte-identical** to main's at 064b070 (nursery-lane compared). Only cars.json, the manifest's
  `cars`/`built_at`, inputs.json and alignment.json's cache key differ (`buildings-s22\cmp_build.py <a> <b>`).
- **Mutation:** `buildings-s22\mut157.py`, 59 mutants (mine plus the reviewer's R1-R20), all killed. The real-data
  test skips in the copy.
- **Review FAIL** (`buildings-s22\review\`). Fixed:
  - the fixture lacked the `cars` key;
  - sources were missing;
  - bays could lie on a road;
  - the door's straight way out was not kept;
  - bends were not read through a corner between two ways;
  - the kerb order (first cars first);
  - 18 untested rules.

  Deferred in D157.1: mapped driveways, slopes, one-way streets, seams.
- Posted on #157 twice:
  - the slice as built, with the kerb placer for town's review;
  - the parked status: the review, the slopes (12-31 % under drive cars), and questions for unreal and town.

## Next
1. **#157 push.**
   - Squash the branch's 4 WIP commits into one (D157.1 must merge once). Rebase onto origin/main, then run check.py
     and `decisions.py check`.
   - Re-review with the `reviewer`: the issue, the diff `origin/main..HEAD`, its last report in
     `buildings-s22\review\`, and the spec `mut157.py`. Baseline: a fresh `git archive` of main with `data\cache`
     junctioned. Remove the junction with `cmd /c rmdir`, never `rm -rf`.
   - Queue with `pushq.py join buildings "#157 ..."`, then `build changed --jobs 3`.
   - Refresh the fixture: `cp build/regions/nursery-lane/manifest.json pipeline/tests/fixtures/`.
   - Run the full pytest and check.py. Run `cmp_build.py` per region against the baseline: only cars.json and the
     keys above may differ.
   - Push, then tell unreal on #157 that cars.json is on main. Camera file `157-parked-cars.json` goes with the first
     push that draws the cars (proposed on #157; unreal has not answered yet).
2. **#157 answers.** Unreal: `pitch_deg`/`roll_deg` now, or town levels the drives. Town: drive polygons in the
   manifest, or `cars.drives()` called by `streets.plan`; and its review of the kerb placer. Then the town-wide step:
   all streets, mapped driveways, one-way streets, seams, the photo where it covers.
3. #153 (p3): port `wip/buildings-153` (0cff76a), spec `buildings-s21\mut153.py`, review, push. Then #30, #152 (p3),
   #154.

Scratch `buildings-s22\` (may be gone):
- `cap_nl.pkl` (`cars.place`' inputs, from before `car_ground`) and `run_cars.py <pkl> [png]`, which re-runs the
  placer in 0.5 s;
- `cap_cars.py` (capture);
- `cmp_build.py`;
- `base\` (main 064b070, all 11 built, `data\cache` a junction);
- `mut157.py`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\`.
`wip/buildings-153` and `wip/buildings-157` stay until each is on main.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render).
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed).
- #110: the 3 flights capped at 8 risers down a bank.
- #111: doors facing gardens.
- #119: the buildings pairs.
- #99: outbuildings from the LIDAR.
