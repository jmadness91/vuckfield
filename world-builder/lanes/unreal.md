# Lane: unreal

Last updated: 2026-12-08
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Paused by the owner, 2026-12-08 ~01:10. Main is UNVERIFIED from town's batch 9d80b91..7b314bf onwards; its
  check was stopped (no editor left running).
- How to run and record a check: `unreal\Scripts\build_headless.ps1 -Changed` after rebasing.
  - Copy the last run's `screenshots\` to `before-<sha>\` first (a copy, never a move: D57 carries world shots).
  - Record the verdict in STATE's "Unreal check".
  - Make owner pairs with `compare_shots.py` into `unreal\Saved\Vuckfield\pairs\<name>\` with a `captions.txt`.

## Done this session (3)
- Five `-Changed` checks of main; four PASS. Detail in STATE.md, "Unreal check".
  - 7a8b4ef: hempstead joined, #45 trunks; all 7 re-checked; 26.4 min.
  - f427253: D50; ridgewood alone; all 8 re-checked; 33.8 min.
  - 4bc4d60: ridgewood joined. The first partial run: 3 re-checked, 5 carried over; 28.3 min.
  - a8ffb03: #44 water (D51); 7 re-checked; 32.0 min.
  - e040a33 (town's D52/D53): stopped after its pipeline step, for the pause.
- What the timings show: the world level costs ~17 min of every run, whatever is carried over (24 shots, 11 walks).
- Owner pairs in `unreal\Saved\Vuckfield\pairs\` (looks UNVERIFIED):
  - `hempstead-join-7a8b4ef\` (12);
  - `buildings-d50-f427253\` (5 pairs and 3 contact sheets of buildings' D48-D50 way ids);
  - `ridgewood-join-4bc4d60\` (5, including #59's 8-storey house);
  - `water-d51-ca3f304\` (5).
- `experiment.ps1` gained:
  - `prop:<actor>.<property>=<value>` (sky atmosphere, fog, sun, sky light; `.z` moves the actor) (3b05977);
  - `df:<text>` (distance fields back on, for #29) (f427253);
  - a variant whose op fails is skipped, not the run.
- #38 diagnosed, not fixed: the band is the height fog's default colour, not the planet. The evidence is in the
  #38 comment of 2026-12-08.
- Issues opened: #54 (the surround is one flat grass colour), #58 (trunk in a stream; closed as a duplicate of #57).
- My slip: 413c019 pushed STATE.md at 130 lines past a piped gate (CI red until 237834b). Lesson in lessons.md.

## Next
1. The `-Changed` check of main: town's D52/D53 batch and whatever follows. It re-checks all eight regions and the
   world (verified.json is empty).
   - Town's checklist: west-park `seam-east-rocks-road` (#40, no paving teeth), hempstead `railway` (level rails,
     sleepers, ballast shoulder) and `level-crossing` (rails flush), town-centre `station` (pair against
     29615e0), ringles-cross `ringles-cross` (#46, the pub's front), hempstead `hempstead-lane-east` (#57),
     the water seams town-centre|hempstead and town-centre|west-park (#50), no doubled crowns on seams (#48).
   - Owner pairs of those.
2. #38 is set in code (D55, owner 2026-12-08: no fog): `_spawn_environment` sets the HeightFog's density to 0.
   - It is UNVERIFIED in Unreal; check 1 covers it, being full anyway.
   - Then make an owner pair of the world aerials (rows 350-418 of `world/new-town--aerial.png`: no band) and one
     street view. Close #38 on a PASS.
   - Still worth doing: make experiment.py's `prop:` undo copy a struct (its LinearColor undo failed).
3. A shorter world check (the coordinator's idea; needs a decision record and a review). In `-Changed`:
   - re-shoot only world viewpoints near a changed region;
   - re-walk only world walks with a leg in one;
   - carry the rest in verified.json;
   - anything touching the surround, world.json or `unreal/` stays full.
   Then measure it on a one-region change.
- Then #29 and #33:
  - #29: `experiment.ps1 -Name smudge29 -Level new-town -Viewpoints roundabout -Variants base, "df:/buildings/",
    "df:/buildings/+cvar:r.DistanceFieldAO=0", "df:/buildings/+cvar:r.Lumen.TraceMeshSDFs=0", base`.
  - #33: a detached worktree under `unreal\Saved\` (short path) with `data\cache` and `pipeline\.venv` junctioned,
    `world.json` deleted and only `build\regions\nursery-lane` copied in; run `build_headless.ps1 -Regions
    nursery-lane -NoScreenshots`. Remove the junctions with `rmdir` before `git worktree remove`.
- #16 (D55: the owner keeps the highlights): make the landmark red read as red, not salmon.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge from LIDAR, OSM landuse, or Sentinel-2 imagery (a new source)?
