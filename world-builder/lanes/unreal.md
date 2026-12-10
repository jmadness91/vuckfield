# Lane: unreal

Last updated: 2026-12-10 (session 14: the -Quick on 0e3a9b7 PASS, 16.3 min, budletts in the world; #138 #139 opened)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to b1741ff** (full, 2026-12-10 14:42-15:37) and **quick-verified up to 0e3a9b7** (17:11-17:27:
  budletts in the world, #127's tarmac). Next full due by 14:42 on 2026-12-11; it walks the budletts join's world walk
  (ringles-cross-to-five-ash-down) and shoots `b32-east-edge` (#139); a -Quick per batch at the coordinator's call.
- Every region has its D108.2 record: a check's pipeline step rebuilds only what later pushes make stale.
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout: `Push-Location <worktree>; & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 |
  Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\run-<sha>.log; Pop-Location`, and follow the log with
  Monitor (grep `-oE` to cut lines: a `| cut` buffers them). The editor log's VUCKFIELD markers time the phases
  (`phases.py` in the scratchpad's `unreal-s14\`, used by three runs now: make it `Scripts\phases.py` when next touched).
  Before launching, list the PC's Python jobs (another lane's `build changed --jobs 3` ran through the 0e3a9b7 quick).
  - Tier 1, every push: `test_unreal_contract.py` (skips a region whose build `inputs.stale()` calls stale).
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 16.3 min on 0e3a9b7: pipeline 14.0 (11 regions rebuilt, the PC shared), world 0.4,
    shots 1.0 (4.4 before D121.1), afters 0.4, smoke walk 0.2.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 55.4 min on b1741ff:
    pipeline 14.8, levels + world 6.6, shots 12.5, afters 0.5, walks 20.9; `reports\full-<sha>\` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
  - The pipeline step rebuilds what the regions' own records call stale (D122.1), as `build changed` does.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Keep 1.0 % for now (#128): a fresh-import
    session's shots differ from a cold load's of the same build by up to 0.95 %.
  - A flagged region view: read it against its world twin (the region level lacks neighbours' crowns and land).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 (12 min) and check.py; never rebuild build/
  to push. No full pytest during a check. Never pipe a gate. Scripts through the Write tool.

## Done this session (14)
- The `-Quick` on 0e3a9b7 (town's budletts join f35d3fc, textures' #127 step 1 ba8671f, buildings' #124 #133):
  **PASS, QUICK-VERIFIED**, 16.3 min; recorded in STATE and `unreal-checks.md`. 12 of 38 world views over 1 %, all
  the tarmac. Pairs captioned: `pairs\127-tarmac-0e3a9b7\` (sunlit road luma 98 -> 124 on Sand Ridge; neither too
  light nor too dark, the light side of aged) and `pairs\32-budletts-join-0e3a9b7\` (seams carry on unbroken; CHECK
  for town: 10 a lip at the region's edge above the surround, 04 the camera 6.8 m from the hall's wall).
- Opened #138 (textures' reviewer note: the vertex-colour check passes a roads.glb whose carriageway lost COLOR_0 while
  a bridge span kept it; measured: west-park has 4 coloured meshes of 16) and #139 (a camera on ground the change adds
  is dropped at prestart: no pair, and its file is never done).
- #128 corrected (comment): the wait for compilation and streaming the plan called for already runs before every shot;
  auto-exposure and Lumen/TAA accumulation are the next suspects, with the experiment to test them.

## Done earlier (sessions 4-13; detail in this file at 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 3418347, 7efcd7b)
- Session 13: the -Full on b1741ff PASS (55.4 min; pairs 105-door-ties, 107-woods-floor); #121, #122 closed; #128
  measured (one build: byte-identical rebuilds; within a session <= 0.04 %; across sessions median 0.3 %, max 0.95 %;
  `experiments\noise-128-world`, `experiments\noise-128-town-centre`); #136 opened.
- Checks PASS from 20cd5dd to b1741ff. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check (91b0801), the camera sight test (now cameras.py), #121 (D121.1/2:
  settle 0.5 + 0.5 s on the world level, 2 + 4 s on region levels; PNG wait), #122 (D122.1), town-centre profiled
  (#124, #125).

## Next
1. The next check at the coordinator's call (a -Quick per batch; the -Full by 14:42 on 2026-12-11).
2. #128 (corrected in session 14, comment on the issue): the check ALREADY waits before every shot:
   `_take` calls `AutomationLibrary.finish_loading_before_screenshot()`, which in 5.8 finishes all asset compilation
   (distance fields and Lumen cards included) and streams all textures. Next suspects for the cross-session 0.3 %
   median / 0.95 % max: adaptive auto-exposure (EV100 1-3, not converged in a 1 s settle, darker in the full) and
   Lumen/TAA accumulation (a 50-frame floor). Test: the cold-load world pass twice, as now and with exposure fixed
   (`experiment.py` `cvar:`), against the full's shots; one experiment session at the coordinator's call.
3. #139 (re-resolve prestart's dropped cameras after the pipeline), #138 (the colour check per mesh); both change
   `unreal/`, so a -Full checks them.
4. #136: one wooded region level measured the same way (forge-rise or harlands), a decision, REGION_SETTLE to 0.5 +
   0.5 s. Then the walks (20.9 min, now the biggest phase), #124/#125 (town-centre's 830 s is the pipeline step). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
