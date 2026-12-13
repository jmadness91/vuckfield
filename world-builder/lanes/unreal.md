# Lane: unreal

Last updated: 2026-12-13 (session 22 handoff: #159's prototype works (6a1cb39); M_Water on wip/unreal-156, unreviewed)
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
  - New bytes: the run log's `new bytes since <sha>: ...` (#146). `imports: N imported, M reused` says nothing on a full.
  - The diff compares at quarter size (a view changed past 1.0 % of pixels). Until D128.1 lands, sessions come up soft
    or sharp, 1.55x apart (#128): `scratchpad\unreal-s19\sharpness.py DIR_A DIR_B`; shots in `experiments\states-128\`.
  - A flagged region view: read it against its world twin (`scratchpad\unreal-s18\twins.py` on report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json` (`cameras.py check <file>`); done: `cameras_done.json`.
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
  instance onto it (textures' NormalTexture drops in). On `wip/unreal-156`: 1ba607a (code, tests, D156.3, cameras
  `156-m-water.json`; 31 of 31 mutants), then e50aed4 (docs, now on main: drop it when landing). NOT reviewed, NOT
  on main. Experiment op `glb:<region>/<key>` swaps in a file of the current build. Shots on #156.
- This worktree's build/ is at 7c5e172 (all 11 rebuilt 21:09, 10.0 min): a ready baseline.

## Done earlier (sessions 4-21; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070)
- 21: #156's SLW spike (D156.1: M_Water is SLW); #159 designed and its `pcg:` op; the -Quick on e29ad25 PASS.
- 20: the -Quick on 31b95c1 PASS; #128's pin reviewed (FAIL, then PASS-WITH-NOTES) on wip/unreal-149; #155 (D155.2).
- 19: the -Full on 9223d56 PASS; #128 found (D128.1's pin on the wip); #149 (D149.1) on the wip; #146 closed. 4-18:
  checks PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content` names their folders;
   fill sources.md's rows (D155.2); commit or undo what the owner's editor changed in tracked files (the uproject,
   Config) before the next check's rebase. #155 closes when the rows are filled.
2. **First: the reviewer on `wip/unreal-156`** (M_Water; from textures' and town's side: the re-parent onto M_Water,
   NormalTexture, TileM, the verifier's check). Fixes stay on the wip branch. TileM waits on textures' tile (#156).
3. **At the pause** (D108.10, the coordinator's call): land `wip/unreal-149` (#149 + #128's pin, reviewed) and
   `wip/unreal-156` (1ba607a only) together, then ONE -Full covers all three.
   - Scratch merge (git merge-tree, 2026-12-13 21:25): main + 149 is clean; + 1ba607a conflicts only in experiment.py's
     imports. Keep both: `from . import _asset_name, _load_manifest, _regions_build_dir, _world_manifest, water,
     world_level_path` and `from .automation import (..., _written, pin_screen_percentage)`.
   - Then check.py, `decisions.py check`, the UE tests (`test_ue_importer_flow`, `test_ue_check_plan`,
     `test_ue_experiment`, `test_ue_settle`, `test_unreal_contract`); push to main, then launch the -Full.
   - In the -Full: `156-m-water.json` and town's `156-water-flow.json`; the report's "flowing water drawn with
     M_Water" check; the river's look and the walks' frame cost.
   - Expect nearly every view flagged (the pin sharpens every shot; its shots become the baseline; the log's `screen
     percentage (was, pinned)` line). It cannot judge #41, #127 s3, #97, #147, #143 d7aadbb (D128.1).
   - Walks' `real_s` against 9223d56's (PIE at 100 %: up to 1.8x the pixels). #149: `pruned N earlier import
     folders`, and no `Failed to load '/Game/Vuckfield/Regions/...` at the next editor start.
   - The wip worktree `scratchpad\unreal-s19\wt149` has a `build` junction: `cmd /c rmdir` it before removing it.
4. #157's car stand-ins when buildings' `cars.json` lands (on wip/buildings-157 at 21:00); #159's next slice (a
   real tuft, the density channel); #160, #161.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
