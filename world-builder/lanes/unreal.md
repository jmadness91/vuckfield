# Lane: unreal

Last updated: 2026-12-13 (session 19: the -Full on 9223d56 PASS; #128 found: the viewport screen percentage; #149 + pin on wip)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 9223d56** (full, 2026-12-13 13:05-13:43, 37.5 min). Next full due by 13:05 on 2026-12-14,
  called at a pause (D108.10), or sooner if `unreal/` changes (`check_plan.UNREAL_SIDE`: the uproject, Config, the
  importer, build_headless, check_plan). The owner walks `L_uckfield` from this worktree's project between checks:
  `tasklist` before any launch; never import or rebuild under the owner's editor.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. One Monitor on the log; keep alive in the foreground with `waitfor.py LOG REGEX 160`
  (165 s chunks at most). Phases: `phases.py` on a copy of `Saved\Logs\Vuckfield.log`; the levels per step:
  `scratchpad\unreal-s19\levels_split.py`. List the PC's Python jobs (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 18.6 min on 73a3168.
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

## Done this session (19)
- The overdue daily -Full on 9223d56 (the uproject's EngineAssociation 5.8, 28c77ba; docs and framework since
  18ef948): **PASS**, 37.5 min, recorded, pushed c60a2f6 (STATE.md, unreal-checks.md, two lessons). Nothing drawn
  changed: `new bytes since 18ef948: none (152 files as then)`; 3 of 144 views over 1.0 %, render state. #146 closed.
- #128 found (`experiments\screenpct-128`, 14:48): the soft state is the editor viewport's screen percentage. On
  hempstead--aerial, base drew 4.56 and realtime mode 1 4.56; manual 100 % drew 7.99 and mode 2 7.99; manual 50 %
  drew 4.07; `r.ScreenPercentage` did nothing. The pin, D128.1 (manual 100 % in both modes before anything is shot,
  "was" values in automation.json and the run log), is e8d40ab on `wip/unreal-149`; 6 of 6 mutants killed; NOT yet
  reviewed.
- #149 (12.3 of 18ef948's 17.8 min of levels + world was in-editor deletes of earlier import folders) is on
  `origin/wip/unreal-149` (7bcbd7d, 018ad9f, f7289ff; D149.1). A check's run leaves earlier import folders,
  and `check_plan.py prune` deletes them on disk after `record` (0.03 s per buildings folder, 0.6 s for all 2,317
  files). It never deletes a folder any `.umap` under Content names. Reviewed twice (PASS-WITH-NOTES, notes fixed);
  32 of 33 mutants killed.

## Done earlier (sessions 4-18; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68)
- Session 18: the -Full on 18ef948 PASS; #128's textures ruled out; #136, #138, #139 closed; #146 written.
- Session 17: the -Quick on 73a3168 PASS; #136 measured (D136.1); the s17 batch (#128's diagnostic, pick_cameras).
- Session 16: the -Full on 8c759dc PASS (45.4 min); the -Quick on 07b7e03 PASS (#101); #139, #138 written.
- Checks PASS from 20cd5dd to 9223d56. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check, cameras.py, #121 (D121.1/2), #122 (D122.1), town-centre profiled.

## Next
1. The mid-session check is a **-Quick on main**, run from main as it stands; `wip/unreal-149` stays off main
   until the pause. The coordinator calls it (f923385 plus whatever textures or buildings push).
2. **At the pause** (D108.10): land `wip/unreal-149`, which holds #149 and #128's pin, then run the -Full.
   - Rebase it, then run check.py, `decisions.py check` and the UE tests (`test_ue_importer_flow`, `test_ue_check_plan`,
     `test_ue_experiment`, `test_ue_settle`, `test_unreal_contract`).
   - Run the reviewer on the pin (e8d40ab).
   - Push it to main, then launch the -Full.
   - Expect nearly every view flagged: the pin sharpens every shot, and that full's shots become the baseline. The
     run log's `screen percentage (was, pinned)` line tells what the session had.
   - Verify #149 on the first full whose bytes changed: the run log's `pruned N earlier import folders` line, and
     no `Failed to load '/Game/Vuckfield/Regions/...` at the next editor start.
   - The wip worktree `scratchpad\unreal-s19\wt149` has a `build` junction: `cmd /c rmdir` it before removing it.
3. Then the walks (21.9 min: 18 world walks 8.9 + 40 region walks 11.5), #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
