# Lane: unreal

Last updated: 2026-12-13 (session 22: #159's PCG prototype ran, works; its sampler fix on main, 6a1cb39)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 9223d56** (full, 37.5 min) and **quick-verified up to e29ad25** (20:05-20:23, 17.8 min).
  Next full due by 13:05 on 2026-12-14, at a pause (D108.10), or sooner if `unreal/` changes (`check_plan.UNREAL_SIDE`).
  The owner walks `L_uckfield` (and adds Fab packs, D155.2) in this worktree's project between checks: `tasklist`
  before any launch; never import or rebuild under the owner's editor.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. One Monitor on the log; keep alive in the foreground with `waitfor.py LOG REGEX 160`
  (165 s chunks at most). Phases: `phases.py` on a copy of `Saved\Logs\Vuckfield.log`; the levels per step:
  `scratchpad\unreal-s19\levels_split.py`. List the PC's Python jobs (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 17.8 min on e29ad25 (pipeline
    14.2 of it, all 11 rebuilt; town-centre 815 s).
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

## Done this session (22)
- #159's PCG prototype ran (20:30-20:41, `Saved\Vuckfield\experiments\pcg-159\`, `pcg-159b\`): runtime grass
  generates around the camera on our terrain in 0.6 s (4/m²) and 1.6 s (16/m²); cost lost in the fps noise. Run 1
  found the sampler's 50 cm default extent capping every density at 1/m² in rows: fixed on main (6a1cb39, 6 of 6
  mutants). `cvar:t.MaxFPS=1000` lifts the editor's 120 fps cap for settle_frames. Verdict and shots on #159.
- #156: COLOR_0 reaches the material as written (5.8 source; the probe in `experiments\water-156b\`). **M_Water**
  (D156.3, `vuckfield_ue/water.py`): murky SLW flowing along COLOR_0; the importer re-parents a flowing file's glTF
  instance onto it (textures' NormalTexture drops in). On `wip/unreal-156` (1ba607a), 31 of 31 mutants; NOT reviewed,
  NOT on main. Experiment op `glb:<region>/<key>` swaps in a file of the current build. Shots on #156.

## Done earlier (sessions 4-21; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070)
- 21: #156's SLW spike (D156.1: M_Water is SLW); #159 designed and its `pcg:` op; the -Quick on e29ad25 PASS.
- 20: the -Quick on 31b95c1 PASS; #128's pin reviewed (FAIL, then PASS-WITH-NOTES) on wip/unreal-149; #155 (D155.2).
- 19: the -Full on 9223d56 PASS; #128 found (D128.1's pin on the wip); #149 (D149.1) on the wip; #146 closed. 16-18:
  fulls on 8c759dc, 18ef948, quicks on 07b7e03, 73a3168, PASS; #136 (D136.1), #138, #139. Checks PASS from 20cd5dd
  on. Tiers (D89), D90 UVs, pick_cameras, experiment.ps1, #16, #38, #33, D57, #29, #121, #122.

## Next
1. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content` names their folders;
   fill sources.md's rows (D155.2); commit or undo what the owner's editor changed in tracked files (the uproject,
   Config) before the next check's rebase. #155 closes when the rows are filled.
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
3. M_Water to main: the reviewer on `wip/unreal-156` (from textures' and town's side: the re-parent, NormalTexture,
   TileM), then rebase, UE tests, push; it is Unreal-side, so the next check is a -Full. Then #157's car stand-ins
   (after buildings' first slice lands), #159's next slice (a real tuft, the density channel), #160, #161.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
