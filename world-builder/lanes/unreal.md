# Lane: unreal

Last updated: 2026-12-11 (session 16: -Full 8c759dc PASS; -Quick 07b7e03 PASS (#101); #128 experiment; #139, #138)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 8c759dc** (full, 2026-12-11 00:24-01:10, 45.4 min) and **quick-verified up to 07b7e03**
  (01:50-02:04, 14.2 min, #101). **The next -Full is due by 00:24 on 2026-12-12**, and the coordinator plans it at
  the pause: it checks #139 and #138 (both `unreal/`) and should shoot `b32-east-edge` as an after (late) at last.
- Every region has a D108.7 record, and `build\textures` holds #125's 108 maps (26.8 MB), so a check's pipeline step
  rebuilds only what later pushes make stale (8c759dc's: nothing, 0.6 min; 07b7e03's: all 11 for #101, 11.2 min).
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout: `Push-Location <worktree>; & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 |
  Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\run-<sha>.log; Pop-Location`. Follow the log with Monitor
  (`tail -F | grep --line-buffered`), and wait in the foreground with `waitfor.py LOG REGEX SECONDS`. Time the
  phases from the editor log's VUCKFIELD markers with `phases.py` (both in `unreal\Scripts\` since #139; a run
  after the check overwrites `Saved\Logs\Vuckfield.log`: the check's is then the newest `Vuckfield-backup-*.log`).
  Foreground waits are moved to the background after 180 s: wait in 175 s chunks. List the PC's Python jobs before
  launching.
  - Tier 1, every push: `test_unreal_contract.py` (skips a region whose build `inputs.stale()` calls stale).
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 9.8 min on f060dfb: pipeline 7.7 (11 regions rebuilt; town-centre's 428 s is the whole
    critical path), world 0.3, shots 1.0, afters 0.3, smoke walk 0.2.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 55.4 min on b1741ff:
    pipeline 14.8, levels + world 6.6, shots 12.5, afters 0.5, walks 20.9; `reports\full-<sha>\` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
  - `imports: N imported, M reused` is a byte check on a quick (glbs filed by SHA-1, all images embedded), not on a
    full (it imports everything afresh: read build file times instead). Read it before the diff.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Keep 1.0 % for now (#128). Shots of
    the same bytes differ between sessions by up to 1.09 %: a whole-session state, sparse or dense (#128).
  - Camera afters (#139): the plan (`--afters`, a tier's run) places the cameras prestart could not (ground the
    change adds) on the new build; they are shot as afters with no before, captioned "placed after the pipeline".
  - A flagged region view: read it against its world twin (the region level lacks neighbours' crowns and land).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 (12 min) and check.py; never rebuild build/
  to push. No full pytest during a check. Never pipe a gate. Scripts through the Write tool.

## Done this session (16)
- The -Full on 8c759dc: **PASS**, 45.4 min; main verified up to 8c759dc. Budletts' level and world walk in full;
  34 of 140 views over 1.0 % against b1741ff, all #127's tarmac, budletts' own level or render state.
- The -Quick on 07b7e03 (#101): **PASS, QUICK-VERIFIED**, 14.2 min; `pairs\101-bend-wedges-07b7e03\` all as meant.
- #128's experiment `experiments\stream-128\`: in a cold (dense) session neither forced streaming nor eye adaptation
  off changes anything (<= 0.06 %); the sparse state is whole-session (comment on #128).
- #139 (reviewed: PASS-WITH-NOTES, every note fixed; 21 mutants killed) and #138 (reviewed: tests FAIL, fixed with
  the reviewer's cases; 16 of 17 mutants killed, 1 equivalent). Both await the next -Full.
- `waitfor.py` and `phases.py` in `unreal\Scripts\`.

## Done earlier (sessions 4-15; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f)
- Session 15: the -Quick on f060dfb PASS (9.8 min; #131 pairs; #125 and D108.7 drew nothing new); #128's far wood.
- Session 14: the -Quick on 0e3a9b7 PASS (16.3 min; pairs 127-tarmac, 32-budletts-join); #138, #139 opened; #128
  corrected. Session 13: the -Full on b1741ff PASS (55.4 min); #121, #122 closed; #128 measured; #136 opened.
- Checks PASS from 20cd5dd to f060dfb. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check, cameras.py, #121 (D121.1/2), #122 (D122.1), town-centre profiled.

## Next
1. The next -Full (at the pause, the coordinator's call): it checks #139 and #138. Read `b32-east-edge`'s after
   (late, NOT CLEAR as placed: 2.7 m short of its target on the building's own facade) and say whether
   32-budletts-join is recorded done; the vertex-colour checks must stay 0 in every region.
2. #136 (a wooded region level measured; REGION_SETTLE to 0.5 + 0.5 s, judged against each view's own noise).
3. #128 next step: test inside a session that goes sparse (the check's own): e.g. after a check's world shots,
   shoot hempstead--aerial again with `r.Streaming.FullyLoadUsedTextures 1` (an automation diagnostic; unreal/).
4. Then the walks (22.0 min, a full's biggest phase); town-centre's build (640 s on 07b7e03, the quick's whole
   pipeline critical path; #124). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
