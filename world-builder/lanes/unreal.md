# Lane: unreal

Last updated: 2026-12-08
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Main is verified in Unreal up to 5956fe6 (c16837d's roofs; STATE.md, "Unreal check"); no editor left running.
- How to run and record a check: `unreal\Scripts\build_headless.ps1 -Changed` after rebasing. Launched from Claude
  Code as a background command, give it a timeout over the run's length (6000000 ms), not the 10-minute default.
  - Copy the last run's `screenshots\` to `before-<sha>\` first (a copy, never a move: D57 carries world shots).
  - Record in STATE's "Unreal check": regions re-checked/carried and (D57) world walks and viewpoints re-done/carried.
    A check is full when the last full one is over 24 h old (last full: c40c3b4, 2026-12-08 12:43).
  - Owner pairs: `compare_shots.py` into `unreal\Saved\Vuckfield\pairs\<name>\` with a `captions.txt`.
  - Close views: `experiment.ps1 -Level world -Camera "id=x,y,z,pitch,yaw"` (world cm: x = (E - 547400) * 100,
    y = (120750 - N) * 100, z = AOD m * 100; yaw 0 east, 90 south). Shoot any "before" on the old level BEFORE the
    check that rebuilds it; shoot its "after" with `-CamerasFrom <before>\spec.json` (the same cameras, exactly).
  - Pick cameras with `python -I unreal\Scripts\pick_cameras.py <id>=way:<osm id>[+<id>] | <id>=bng:<E>,<N>`: clear
    sight lines past crowns and buildings (roofs from above; road spots along and across). Hand-placed street cameras
    missed twice (a gable wall; the shop in front).
- Don't run the full pytest during a check (it slowed one from ~34 to 46 min). Run it before, or after the pipeline
  step only the tests the change touches.
- "Before" shots for town's #19 step (b) (the ground under and beside every carriageway levelled), on the fa9beba
  level: `experiments\before-19-61-fa9beba\` (cameras in its `spec.json`): belmont, eastbourne-s, eastbourne-n, rocks,
  bird-in-eye, each `-across` (eye height, looking across the road) and `-along`. Shoot the same cameras after the
  check that brings #19 (they are the first 10 of that spec), then pair them into `pairs\roads-19-<sha>\`.
- "Before" shots for buildings' next batch, on the c16837d level: `experiments\before-71-70-69-c16837d\` (32 views:
  #71 `r71-*` tagged-across gables, 7 places; #70 `r70-nt52-close-*`, 52 New Town; #69 `r69-*`, the 14 touching pairs
  split by a seam). After the check that brings them: `-CamerasFrom` that spec, pairs per issue.

## Done this session (6)
- `before-55-52-53-b5f391e` on b5f391e's level (17 views: #55's four wall-box roofs, #52's four offset outlines, Holy
  Cross's tower), then the check of 5956fe6 (c16837d): PASS, 7 re-checked, ridgewood carried, 38.7 min. Afters by
  `-CamerasFrom` (cameras identical). Pairs `roofs-55-52-53-c16837d\` (18, captions).
- `unreal/Scripts/pick_cameras.py` (session 5's scratchpad picker, cleaned) and `experiment.ps1 -CamerasFrom`.
  Reviewer: FAIL (crowns started too high for conifers), then PASS-WITH-NITS; all fixed.
- Befores for #71/#70/#69 on c16837d's level (coordinator's ask; #69's pairs found from OSM: 14).

## Done session (5)
- #29 follow-up (experiment `smudge29`): the smudge is distance-field AO alone; buildings back in distance fields
  with DFAO off render exactly as base, so they add nothing visible. D36 stays; numbers on #29.
- `before-*` shots for #63 and #65 (Now). Camera picker with a line-of-sight test against crowns and buildings:
  side cameras at crown height landed inside trees twice.
- Check of c9b74c2 (buildings' #63 D60): AUTOMATION PASS, all 8 re-checked, 35.0 min. Pairs `semis-63-c9b74c2\`
  (12 views; 51-63 High Street unchanged as intended; asked buildings about Framfield Road 113-117's slate end).
  First launch stopped 1 min in (a 10-min tool timeout on a 35-min run) and relaunched.
- Check of bf47b2e (town's fa9beba #65 D61): PASS, all 8 re-checked, 41.8 min. Pairs `grading-d61-fa9beba\` (12).
- Check of b5f391e (buildings' #61 D62): PASS, D57's first partial run: 2 regions re-checked, 6 carried; world 21 of
  24 viewpoints and 6 of 11 walks re-done; 20.6 min. `_shoot` kept the carried PNGs (byte-identical). Pairs
  `roofs-61-b5f391e\`.

## Done session (4)
- Checks of main, all AUTOMATION PASS (detail in STATE.md):
  - 20cd5dd (town's D52/D53 batch, buildings' D54, D55 no fog): full, 52.4 min.
  - 2db228e (town's D56 rails, my #16): all 8 re-checked, 35.2 min.
  - c40c3b4 (town's 0c1cec9 D56 revised, #33, D57): full, 50.6 min.
  - 1b8bfac (town's 51babc8 #40 D58, buildings' 8cfb1da #41 D59): all 8 re-checked, 40.5 min.
- Owner pairs (looks UNVERIFIED) in `unreal\Saved\Vuckfield\pairs\`:
  - `fog-off-d55-20cd5dd\` (#38), `buildings-d54-20cd5dd\`, `town-checklist-20cd5dd\`;
  - `landmark-red-16-2db228e\`, `rail-d56-0c1cec9\`, `pavements-d58-1b8bfac\`, `outlines-41-1b8bfac\`.
- Fixed and pushed:
  - #16 landmark red written linear (8922d35). The owner says the red is fine: keep it (#16 closed by the owner).
  - #38 closed: no height fog (D55), measured on all six world aerials (band depth 25-48 -> 0.2-3.6 luma).
  - #33 (c40c3b4): a fresh folder's first run spawned DefaultPawn. Blueprint instances copy only the defaults that
    differed when their class compiled; ensure_player now recompiles after setting them. Verified in a fresh worktree.
  - experiment.py's `prop:` undo copies a struct (b042089); verified in Unreal (red fog, then density only: no red).
  - D57, the shorter world check (cd47e9c): world walks and viewpoints far from any change are carried over.
    Reviewer PASS after two rounds. Its partial path has not run yet (both checks since were all-region).
- Issues: opened #62 (region levels show black past their edge since D55; left as it is); closed #38, #33.
- Slip: pytest in a fresh WIP worktree built every region and downloaded source data before I stopped it
  (lessons.md: `VUCKFIELD_TEST_BUILD=0` there). Nothing reached the lane's `build/`.

## Next
1. Keep main verified: a `-Changed` check whenever town or buildings push output-changing commits (town: #19 step (b),
   then #32's next region; buildings: more roofs). The next one after 12:43 on 2026-12-09 is full (24 h, D57).
   - D57 measured on b5f391e (STATE.md). Still UNVERIFIED in Unreal: the world spawn check when no world walk is due.
2. Owner pairs after the check that brings #19, from the `before-19-61-fa9beba\` shots in Now.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge from LIDAR, OSM landuse, or Sentinel-2 imagery (a new source)?
- #62: does the black past a region level's edge matter (check levels only)?
