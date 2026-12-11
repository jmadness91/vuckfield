# Lane: unreal

Last updated: 2026-12-11 (session 18: the -Full on 18ef948 PASS; #136, #138, #139 closed; #146 on main)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 18ef948** (full, 2026-12-11 06:21-07:17, 55.8 min). Next full due by 06:21 on 2026-12-12,
  or sooner if `unreal/` changes (`check_plan.UNREAL_SIDE`: build_headless, check_plan, the importer, Config).
- **#146 on main** (09a720e..31c4f6c; review FAIL, then PASS-WITH-NOTES, notes fixed): the diff report's
  second line, `new bytes since <sha>: <region>: <files>; ... (N files as then)`, from the prints kept with the
  reference shots (only when plan.json is the recorded level's, else "not known"). baseline-full's meta is backfilled
  for 18ef948. UNVERIFIED in a real run: the next check of either tier is its first (shots_report.py is outside
  UNREAL_SIDE: no full falls due for it).
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. One Monitor on the log; keep alive in the foreground with `waitfor.py LOG REGEX 160`
  (165 s chunks at most). Phases: `phases.py` on a copy of `Saved\Logs\Vuckfield.log`. List the PC's Python jobs
  (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 18.6 min on 73a3168.
  - Tier 3 `-Full`: 55.8 min on 18ef948: pipeline 10.7 (all 11 rebuilt), levels + world 17.8 (10.2 on 8c759dc, not
    split yet), shots 4.0 (D136.1: 102 region shots in 3.0, was 11.6), walks 21.9.
  - New bytes: until #146 lands, read them against a snapshot of the import folders taken before the launch
    (`scratchpad\unreal-s18\bytes_read.py snap`, then `read`); `imports: N imported, M reused` says nothing on a full.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Sessions come up sparse (18ef948 full,
    73a3168, 07b7e03, f060dfb quicks) or dense (8c759dc full, 0e3a9b7 quick): #128.
  - A flagged region view: read it against its world twin (`scratchpad\unreal-s18\twins.py` on report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; check one with
  `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json` (none due now).
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only: pytest with VUCKFIELD_TEST_BUILD=0 (12.5 min now) and check.py; never rebuild build/ to push.

## Done this session (18)
- The pause's -Full on 18ef948 (textures' #127 step 2 D127.3, town's #142 D142.1, buildings' D59.2, the lane's #139,
  #138, s17 batch with D136.1): **PASS**, recorded, pushed 3406b5e (STATE.md, unreal-checks.md, two lessons). Pairs
  judged, all as meant: `127-paving-18ef948` (the kerb's top edge clean at full size: glb.wrap's clamp holds),
  `142-strips-18ef948` (mixed with #127's materials), `59-sawmill-close-18ef948`. 111 of 144 views over 1.0 % (the
  paving town-wide); D136.1 holds against the world twins. #138: 0 meshes lost colour in 72 files.
- #128: the diagnostic's first run: a sparse session; forcing the textures streamed 833 MB (from 10.8) and moved
  the view 0.00 %: texture mips ruled out (comment on #128).
- #136, #138, #139 closed with their numbers. #146 opened: the run log's new-bytes line in shots_report.py (two review rounds; 29 of 29 mutants
  killed over both UE test files); pushed with this handoff.

## Done earlier (sessions 4-17; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e)
- Session 17: the -Quick on 73a3168 PASS; #136 measured (D136.1); the s17 batch (#128's diagnostic, pick_cameras).
- Session 16: the -Full on 8c759dc PASS (45.4 min); the -Quick on 07b7e03 PASS (#101); #139, #138 written.
- Checks PASS from 20cd5dd to 18ef948. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check, cameras.py, #121 (D121.1/2), #122 (D122.1), town-centre profiled.

## Next
1. The next check (the coordinator's call): read #146's `new bytes since` line in the run log against what the
   batch changed (and the snapshot way, `bytes_read.py`, once more); if they agree, close #146.
2. #128: textures ruled out; in the diagnostic's slot force a geometry or Lumen variable instead (crowns' LOD or cull
   distance at 500 m+: `r.StaticMeshLODDistanceScale`, `foliage.LODDistanceScale`; Lumen's scene), printing its
   measurable effect beside the shot (lessons, 18ef948). An unreal/ change: the next run goes full.
3. A full's "levels + world" (17.8 min on 18ef948, 10.2 on 8c759dc): split per step from `scratchpad\unreal-s18\
   editor-18ef948.log` (import, place, check, save per region) before any fix. Then the walks (21.9 min), #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
