# Lane: unreal

Last updated: 2026-12-10 (session 11: check tiers #103 D89, full-precision UVs #102 D90; both closed and verified)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`. Runs the Unreal
check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Session 12 (2026-12-10, a background agent of the coordinator). Main is verified up to 351174a: full on 2fedd7e,
  quick on 351174a (STATE, "Unreal check"). The next -Full is due by 00:20 on 2026-12-11.
- #121 (D121.1) and #122 (D122.1) are on main, UNVERIFIED in a check: a shot settles 0.5 s + 0.5 s (50 frames each,
  was 2 + 4 s) and waits for its PNG (was 1 s): ~1.5 s a shot, was 7.4 (experiments settle-121 and passes-121, world
  level only); the pipeline step rebuilds what `inputs.stale()` calls stale. Both are `unreal/` changes: the next
  check is a full (the day's), which rebuilds all 10 regions once (no inputs.json yet) and re-shoots baseline-full at
  the new settle. Read its region-level views against D121.1's revert trigger.
- Profiling (goal 3): town-centre's build is 56 % roof fitting (#124, buildings), and every region remakes the
  texture maps, 67-74 s each (#125, textures). #128: the diff threshold (render noise is <= 0.04 % on one build).
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout, piped to `Saved\Vuckfield\run-<sha>.log` (Tee-Object) so a monitor can follow it.
  - Tier 1, every push: `test_unreal_contract.py`. CI builds every region, so it always runs there; locally it
    skips with VUCKFIELD_TEST_BUILD=0 or a build/ older than the pipeline's inputs.
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 16.7 min on 351174a (pipeline 10.8 of it).
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 60.9 min on 2fedd7e;
    walks at 5x (a failure walked again at 3x); `reports\full-<sha>\report.txt` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
    A quick run's world shots are diffed against `previous\` (`reports\quick-<sha>\`).
  - The diff compares at quarter size; a view changed past 1.0 % of pixels (shots_report.py; lessons 2026-12-10).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 and check.py; never rebuild build/ to push.
  No full pytest during a check. Never pipe a gate. Write scripts with the Write tool: heredocs ate `\b`, `\x` and
  `\0` three times this session.

## Done this session (11)
- #102 (D90): 8718283. Full-precision UVs; region-wide meshes build no distance field, in one rebuild with Nanite off;
  map-check asserts (UV precision, COLOR_0 kept); surround UVs from the world origin. Verified by 2fedd7e's full PASS.
- Tiers (D89): a362807, review fixes 1534cc8 and 18fc142 (the reviewer FAILed the first version: record() would refuse
  every streamed run), tonight's calibration and -Jobs 4 in the handoff. Tier 1 found #104 (fixed by textures).
- Checks: -Full on 2fedd7e PASS (60.9 min, 26 camera pairs: 89, 96, ground); -Quick on 351174a PASS (16.7 min, #90's
  4 pairs). Pairs captioned. Pruned 6.5 GB of old befores. Issues: opened #104 (town, closed), #107 (textures:
  ground under dense trees near black); closed #102, #103.

## Done earlier (sessions 4-10; detail in this file at 0eb56c7, 1207d0c, 0123eb0 and 57f7ea9)
- Checks PASS from 20cd5dd to e72882f. pick_cameras.py, experiment.ps1, #16, #38 (D55), #33, D57, #29 (D36), the map
  check (91b0801), the camera sight test (now cameras.py).

## Next
1. The next check after the pause: whatever lands first gets `-Quick`, but tonight's handoff changed check_plan.py and
   build_headless.ps1 (the Unreal side), so it imports everything afresh (~+5 min); the next `-Full` is due by 00:20
   on 2026-12-11.
2. Full-run time: after D121.1 the shots should take ~3.5 min, not 16.7; the walks (19.9 min) are the biggest phase,
   then the pipeline (town-centre's ~10.5 min floor: #124, #125). #128 after the full.
3. #54 (the land past the edge) on the owner's word; #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
