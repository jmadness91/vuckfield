# Lane: unreal

Last updated: 2026-12-11 (session 17: -Quick 73a3168 PASS (#59, #106, #127 step 2); #136 measured; the s17 batch)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 8c759dc** (full, 2026-12-11 00:24-01:10) and **quick-verified up to 73a3168** (03:33-03:52,
  18.6 min). **The pause's -Full** (the coordinator's call; due by 00:24 on 2026-12-12) must check, all UNVERIFIED in a
  full: #139 (late cameras; worked on the quick: `b32-east-edge` placed and shot), #138 (colour check mesh by mesh; 0 in
  all 11 on the quick), **the s17 batch** (the commit before this file's: #128's diagnostic, D136.1, pick_cameras), and **D136.1's first
  run**: region views at 0.5 + 0.5 s against 2 + 4 s baselines. That diff cannot isolate D136.1 (cross-session spread
  up to 0.6 %, 1.2 % on unchanged bytes): read flagged region views against their pairs; up to ~0.8 mean luma on a view
  like forge-close is expected. Then read the log's `stream-128` lines (#128): the two shots, `was / forced / set back`;
  compare `diagnostics\stream-128\hempstead--aerial--again.png` and `--fully-loaded.png` with the run's own world shot
  and with `baseline-full` (dense) by `shots_report.diff_pct`; the stats in the editor log (`Texture Streaming Stats`).
  It shows something only if that session comes up sparse (hempstead--aerial ~1.09 % against 8c759dc's).
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Follow the log with Monitor; wait in the foreground with `waitfor.py LOG REGEX 160`
  (165 s chunks at most: 180 s moves the call to the background). Phases: `phases.py` on the editor log (copy it before
  any later editor run overwrites `Saved\Logs\Vuckfield.log`). List the PC's Python jobs before launching.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 18.6 min on 73a3168: pipeline
    13.1 (town-centre 741 s), world 3.0 (everything re-imported: unreal/ changed since the last full), shots 1.0.
  - Tier 3 `-Full`: 45.4 min on 8c759dc (shots 12.6, walks 22.0); D136.1 should take ~9 min off the shots.
  - `imports: N imported, M reused` is a byte check only on a quick that reuses; otherwise read the import folders'
    creation times (`scratchpad\unreal-s17\new_folders.py`; lessons, Unreal 73a3168).
  - The diff compares at quarter size; a view changed past 1.0 % of pixels (#128: keep 1.0 %). Sessions come up
    sparse (b1741ff full, f060dfb, 07b7e03, 73a3168 quicks) or dense (0e3a9b7 quick, 8c759dc full, two cold loads).
  - Camera afters (#139): cameras prestart could not place are placed after the pipeline and shot as afters only.
  - A flagged region view: read it against its world twin (the region level lacks neighbours' crowns and land).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; check one with
  `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only: pytest with VUCKFIELD_TEST_BUILD=0 (14.6 min now) and check.py; never rebuild build/ to push.

## Done this session (17)
- The -Quick on 73a3168 (buildings' #59 D59.1, textures' #106 D106.1, town's #127 step 2 D127.2): **PASS,
  QUICK-VERIFIED**, pushed 5665120. Pairs all as meant: `59-trefoil-shells`, `106-courses`, `127-paved-by` (no visible
  change), `32-budletts-join` (now done). World diff 0 of 42 over 1.0 %. A sparse session (#128).
- #136 measured on forge-rise (`experiments\settle-136-forge-rise`, comment on #136): cold 0.5 + 0.5 s within each
  view's own noise. D136.1 recorded.
- The s17 batch ("#128 streaming diagnostic after the world shots; D136.1 ..."; reviewer FAIL, then PASS-WITH-NOTES,
  notes fixed): #128's diagnostic in each run that shoots hempstead--aerial (after the afters, before the walks; never
  fails a run, its waits guarded), D136.1 (`REGION_SETTLE` 0.5 + 0.5 s), pick_cameras' `GROUND_MATERIALS` (M_tarmac,
  M_paving, M_footway, M_path: textures' #127 materials). Mutation checks 39 of 39 killed. UNVERIFIED in Unreal.

## Done earlier (sessions 4-16; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707)
- Session 16: the -Full on 8c759dc PASS (45.4 min); the -Quick on 07b7e03 PASS (#101); #128's stream experiment; #139,
  #138 written and reviewed. Session 15: the -Quick on f060dfb PASS (#131). Session 14: the -Quick on 0e3a9b7 PASS.
- Checks PASS from 20cd5dd to 73a3168. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check, cameras.py, #121 (D121.1/2), #122 (D122.1), town-centre profiled.

## Next
1. The pause's -Full (the coordinator's call): what to read is under Now. Then close #139, #138, #136 if they hold.
2. #128 from the diagnostic's result: if forcing turns a sparse session dense, force the loads before the world shots
   (an unreal/ change); if not, `InvestigateTexture` on a crown or floor texture in the sparse state.
3. The walks (22.0 min, a full's biggest phase); town-centre's build (741 s on 73a3168, the quick's critical path;
   #124). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
