# Lane: unreal

Last updated: 2026-12-08
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Main is verified in Unreal up to bfc138a (new-barn-lane joined; STATE.md, "Unreal check"). Queued, each its own
  `-Changed` check, coordinator's order: buildings' #72 D71/#74 D72, town's #73 (terrain and buildings in all nine
  regions), textures' #76 walls (land `wip/unreal-normals` just before it, Next 2).
- How to run and record a check: `unreal\Scripts\build_headless.ps1 -Changed` after rebasing. Launched from Claude
  Code as a background command, give it a timeout over the run's length (6000000 ms), not the 10-minute default.
  Message the coordinator before launching: the textures lane's previews and a Blender renderer share the PC.
  - Copy the last run's `screenshots\` to `before-<sha>\` first (a copy, never a move: D57 carries world shots).
  - Record in STATE's "Unreal check": regions re-checked/carried and (D57) world walks and viewpoints re-done/carried.
    A check is full when the last full one is over 24 h old (last full: c40c3b4, 2026-12-08 12:43).
  - If the script's parent dies (a coordinator restart kills background parents) the editor runs on: wait for it to
    exit, read `automation.json`, then `check_plan.py record` by hand (it refuses a stale or failed run).
  - Owner pairs: `compare_shots.py` into `unreal\Saved\Vuckfield\pairs\<name>\` with a `captions.txt`.
  - Close views: `experiment.ps1 -Level world -Camera "id=x,y,z,pitch,yaw"` (world cm: x = (E - 547400) * 100,
    y = (120750 - N) * 100, z = AOD m * 100; yaw 0 east, 90 south). Shoot any "before" on the old level BEFORE the
    check that rebuilds it; shoot its "after" with `-CamerasFrom <before>\spec.json` (the same cameras, exactly).
  - Pick cameras with `python -I unreal\Scripts\pick_cameras.py <id>=way:<osm id>[+<id>] | <id>=bng:<E>,<N>`: clear
    sight lines past crowns and buildings (roofs from above; road spots along and across). Hand-placed street cameras
    missed twice (a gable wall; the shop in front).
- Don't run the full pytest during a check (it slowed one from ~34 to 46 min). Run it before, or after the pipeline
  step only the tests the change touches.
- Befores for all three queued batches, on bfc138a's world level: `experiments\before-72-73-74-76-bfc138a\` (33
  views; cameras in its spec.json). #72/#74 `r71-oaklea-*`, `r72-*`, `r55-*`, `r74-*` (16); #76 `w76-*` (7: four
  viewpoints as fixed cameras, the tile-hung house's S and E faces, the weatherboard); #73 `r73*` (10). After EACH
  batch's check, before the next one rebuilds: `experiment.ps1 -CamerasFrom` that spec, then pair that batch's ids
  (`compare_shots.py`; scripts and `diffpairs.py`, changed share per view, in `experiments\pending-scripts\`).

## Done this session (7)
- Took over session 6's check of f13abb8 after the coordinator's restart killed its script: the editor ran on and
  passed; recorded by hand (`check_plan.py record`). PASS, all 9 re-checked, 39.6 min. Afters for #71/#69 by
  `-CamerasFrom`; pairs `roofs-71-69-f13abb8\` (28).
- Check of bfc138a (new-barn-lane joined): PASS, 4 re-checked, 5 carried, world 30/30 and 14/14, 38.9 min. Pairs
  `new-barn-lane-join-bfc138a\` (6 before/after from befores on f13abb8's level, 6 after-only new viewpoints).
- Textures lane's ask: the map check, reviewed twice, parked on `wip/unreal-normals` (Next 2).

## Done session (6)
- Checks PASS: 5956fe6 (c16837d, 7 re-checked, 38.7 min; pairs `roofs-55-52-53-c16837d\`), ba08aa9 (town's b95fe0b,
  #19 step (b) D66; all 8, 42.4 min; pairs `roads-19-b95fe0b\`, with #73's three worse spots).
- `unreal/Scripts/pick_cameras.py` (session 5's scratchpad picker, cleaned) and `experiment.ps1 -CamerasFrom`.
  Reviewer: FAIL (crowns started too high for conifers), then PASS-WITH-NITS; all fixed.
- Befores for #71/#70/#69 on c16837d's level, then again on b95fe0b's (`before-71-69-b95fe0b\`).

## Done session (5)
- #29 follow-up (experiment `smudge29`): the smudge is distance-field AO alone; buildings back in distance fields
  with DFAO off render exactly as base, so they add nothing visible. D36 stays; numbers on #29.
- Checks PASS: c9b74c2 (#63, 35.0 min), bf47b2e (#65, 41.8 min), b5f391e (#61, D57's first partial run, 20.6 min:
  2 regions re-checked, 6 carried; `_shoot` kept the carried world PNGs byte-identical). A first launch stopped 1 min
  in (a 10-min tool timeout on a 35-min run). Camera picker with a line-of-sight test (side cameras at crown height
  had landed inside trees twice).

## Done session (4)
- Checks PASS: 20cd5dd (full), 2db228e, c40c3b4 (full), 1b8bfac; pairs listed in STATE's Owner asks. Fixed: #16
  (landmark red linear), #38 (no fog, D55), #33 (DefaultPawn on a fresh folder), experiment `prop:` undo, D57 (cd47e9c).
  Opened #62. Slip: pytest in a fresh worktree built and downloaded everything (lessons.md, `VUCKFIELD_TEST_BUILD=0`).

## Next
1. Keep main verified: the three queued checks (Now), each with its afters and pairs; then town's #51/#64. The next
   check after 12:43 on 2026-12-09 is full (24 h, D57). Still UNVERIFIED in Unreal: the world spawn check when no
   world walk is due. Message the coordinator before each launch (shared PC).
2. The textures lane's map check is on origin `wip/unreal-normals` (428a57b; reviewer PASS-WITH-NITS twice, fixed):
   a slot fails as "unmapped" when its glb material's T_x_N or T_x_ORM is not sampled or not in its own parameter,
   "untiled" when a map's Interchange `<map>_TilingMethod` differs from the glb sampler (mirrored facades). On hold
   (coordinator): it changes the Unreal side, so the check after it is full. Rebase it onto main just before
   textures' batch 1 (#76) pushes; that check is the first to run it in Unreal (all maps REPEAT until then).
3. Measure the import time in batch 1's check: each region's buildings.glb carries its own copies of the same ~60
   maps (~+11 MB a region). Then decide on a cross-region texture dedupe on import (one shared texture folder).

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge from LIDAR, OSM landuse, or Sentinel-2 imagery (a new source)?
- #62: does the black past a region level's edge matter (check levels only)?
