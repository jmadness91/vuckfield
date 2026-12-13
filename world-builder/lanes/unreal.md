# Lane: unreal

Last updated: 2026-12-13 (session 20: the -Quick on 31b95c1 PASS, four pairs as meant; the pin reviewed, on wip; #155 next)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 9223d56** (full, 37.5 min) and **quick-verified up to 31b95c1** (16:30-16:48, 17.6 min).
  Next full due by 13:05 on 2026-12-14,
  called at a pause (D108.10), or sooner if `unreal/` changes (`check_plan.UNREAL_SIDE`: the uproject, Config, the
  importer, build_headless, check_plan). The owner walks `L_uckfield` from this worktree's project between checks:
  `tasklist` before any launch; never import or rebuild under the owner's editor.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. One Monitor on the log; keep alive in the foreground with `waitfor.py LOG REGEX 160`
  (165 s chunks at most). Phases: `phases.py` on a copy of `Saved\Logs\Vuckfield.log`; the levels per step:
  `scratchpad\unreal-s19\levels_split.py`. List the PC's Python jobs (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 17.6 min on 31b95c1 (pipeline
    14.1 of it, all 11 rebuilt).
  - Tier 3 `-Full`: 37.5 min on 9223d56 (nothing rebuilt): pipeline 0.9, levels + world 10.1, shots 4.0, walks 21.9.
    55.8 on 18ef948 (bytes changed): pipeline 10.7, levels + world 17.8 of which 12.3 deleting earlier import
    folders (#149).
  - New bytes: the run log's `new bytes since <sha>: ... (N files as then)` (#146, closed: on 9223d56 "none", as the
    import folders said). `imports: N imported, M reused` says nothing on a full.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Until D128.1 lands, sessions come up
    soft or sharp (every view 1.55x apart in Laplacian energy): the editor viewport's screen percentage (#128,
    found 2026-12-13). Read it with `scratchpad\unreal-s19\sharpness.py DIR_A DIR_B` or `sharp_exp.py`; a soft and a
    sharp session's world shots are kept in `Saved\Vuckfield\experiments\states-128\`.
  - A flagged region view: read it against its world twin (`scratchpad\unreal-s18\twins.py` on report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; check one with
  `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json` (none due now).
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (D108.10): `check.py`, then `VUCKFIELD_TEST_BUILD=0 python -m pytest -q tests/test_pipeline.py
  tests/test_inputs.py` in `pipeline/` (66 s); never rebuild build/ to push.

## Done this session (20)
- The -Quick on 31b95c1 (town #147 f923385, #97 d16f957; textures #127 step 3 621f7a8; buildings #41 44e9bc0):
  **PASS, QUICK-VERIFIED**, 17.6 min, recorded; 1 of 42 world views over 1.0 % (#97's, 7.1 %); a sharp session like
  9223d56's (#128 ratio 1.000). Pairs judged, all as meant: `pairs\127-flags-31b95c1\` (read at full size: courses
  with the kerb), `147-high-street-flags-31b95c1\`, `41-one-side-trims-31b95c1\` (the Oast House keeps its kiln;
  06 Monks Walk's roof went flat), `97-framfield-terrace-31b95c1\`. Verdicts on #147, #97, #127, #41 (#41 closed).
- #128's pin reviewed twice: FAIL (the tiers' streamed path untested; D128.1's "was" claim), then PASS-WITH-NOTES,
  notes fixed. `origin/wip/unreal-149` is now #149 (0c9aa2b..ad3c2bc) + the pin d60ccbe, e1606d6, f0f1605 on
  d7aadbb: a probe and read-back, a log line when pinned, a failed pin keeps baseline-full, D128.1 corrected.
  209 UE tests pass; mutants 17 of 17 (lane) and 9 of 9 (reviewer's) killed.

## Done earlier (sessions 4-19; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf)
- Session 19: the -Full on 9223d56 PASS; #128 found (the viewport's screen percentage, D128.1 pin on the wip);
  #149 drafted and reviewed (D149.1, prune after record); #146 closed.
- Sessions 16-18: fulls on 8c759dc and 18ef948, quicks on 07b7e03 and 73a3168, all PASS; #136 (D136.1), #138, #139.
- Checks PASS from 20cd5dd on. Tiers (D89), D90 UVs, pick_cameras, experiment.ps1, #16, #38, #33, D57, #29, #121, #122.

## Next
1. **#155 first** (it unblocks the owner): the git-ignored folder(s) under `unreal/Content` where Fab content lands
   (from Fab's docs, no editor), both .gitignore files, a check.py rule failing on any tracked file there (with its
   test), sources.md's "Non-open art assets" columns; tell the coordinator the folder and the owner's steps. A .py
   change: the full pytest gate. Read `world-builder/memory/research/2026-12-13-foliage-water-cars.md` first.
2. **At the pause** (D108.10): land `wip/unreal-149` (#149 + #128's pin, reviewed), then run the -Full.
   - Rebase it, then check.py, `decisions.py check`, the UE tests (`test_ue_importer_flow`, `test_ue_check_plan`,
     `test_ue_experiment`, `test_ue_settle`, `test_unreal_contract`); push to main, then launch the -Full.
   - Expect nearly every view flagged: the pin sharpens every shot, and that full's shots become the baseline. The
     run log's `screen percentage (was, pinned)` line tells what the session had. It cannot judge #41, #127 s3, #97,
     #147 (pairs on 31b95c1 stand) nor #143 d7aadbb (D128.1): a -Full on main first would separate them.
   - Compare its walks' `real_s` and verdicts with 9223d56's (PIE now draws at 100 %: at most 1.8x the pixels).
   - Verify #149 on the first full whose bytes changed: the run log's `pruned N earlier import folders` line, and
     no `Failed to load '/Game/Vuckfield/Regions/...` at the next editor start.
   - The wip worktree `scratchpad\unreal-s19\wt149` has a `build` junction: `cmd /c rmdir` it before removing it.
3. Then, in order: #156 (SLW under SM5 spike), #159 (PCG spike), #160 (driving prototype, after the owner claims
   City Sample Vehicles), #161. stream-128 can retire (its question is answered: #128).

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
