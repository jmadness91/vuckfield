# Lane: unreal

Last updated: 2026-12-14 04:30 (session 24 handoff: #168 and D108.12 on main, 3b30b95; hedges and TileM on a wip)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 2b2437b** (full, 22:13-22:50, 36.4 min). Next full due by 22:13 on 2026-12-14, at a pause
  (D108.10). It is now due anyway: 3b30b95 changed `unreal/` (#168, D108.12), and textures' #158 crowns rebuild all 11.
  That -Full is D108.12's trial: compare its Unreal step with 2b2437b's 35.6 min and post the verdict on #108 (the
  trial is dropped at +10 %). It is also the selftest's first check (`testing tools: PASS/FAIL` under each part).
  The owner walks `L_uckfield` (and adds Fab packs, D155.2) in this worktree's project between checks: `tasklist`
  before any launch; never import or rebuild under the owner's editor.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Keep alive in the foreground with `unreal\Scripts\waitfor.py LOG ^AUTOMATION 160`
  (165 s chunks at most); a Monitor on the run log sees nothing until the end (it is written at the end).
  Phases: `unreal\Scripts\phases.py` on a copy of `Saved\Logs\Vuckfield.log`; the levels per step:
  `scratchpad\unreal-s19\levels_split.py`. List the PC's Python jobs (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 17.8 min on e29ad25 (pipeline
    14.2 of it, all 11 rebuilt; town-centre 815 s).
  - Tier 3 `-Full`: 36.4 min on 2b2437b (nothing rebuilt): pipeline 0.5, levels + world 9.6, shots 4.0, walks 21.9.
    55.8 on 18ef948 (bytes changed): pipeline 10.7, levels + world 17.8, of which 12.3 deleting earlier import
    folders. Since #149 a run prunes them at its end (54 folders, 2157 MB, in 1.7 s).
  - New bytes: the run log's `new bytes since <sha>: ...` (#146). `imports: N imported, M reused` says nothing on a full.
  - The diff compares at quarter size (a view changed past 1.0 % of pixels). Since D128.1 every check pins the
    viewport at manual 100 %: its shots match the sharp sessions (energy 1.05x 9223d56's;
    `scratchpad\unreal-s19\sharpness.py DIR_A DIR_B`).
  - A flagged region view: read it against its world twin (`scratchpad\unreal-s18\twins.py` on report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json` (`cameras.py check <file>`); done: `cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (D108.10): `check.py`, then `VUCKFIELD_TEST_BUILD=0 python -m pytest -q tests/test_pipeline.py
  tests/test_inputs.py` in `pipeline/` (63 s); never rebuild build/ to push.

- **The testing tools (#168, D168.1)** in any Play of the editor (never a cooked game, never a check's own Play):
  the overlay (top right: BNG, grid ref, lat/lon, ground and eye m OD, bearing, Unreal xyz, level, region, build).
  **F6** hides it; **F7** copies the view as camera-file entries; **Tab** the travel list (Up/Down, Right opens,
  Left closes, Enter goes). Console: `py vf.py go <E N | TQ ...>`, `view <x,y,z,pitch,yaw>`, `back`, `list`, `copy`,
  `overlay on|off`, `where`, `help`. Off: `-VuckfieldNoDevTools` or `VUCKFIELD_DEVTOOLS=0`. Every check runs its
  selftest after the world's walks; `experiment.ps1 -Name x -Level world -Play` runs it live (real keys, clipboard).

## Done this session (24)
- D108.12: build_headless.ps1 records its step (`pushq.py check pipeline|unreal|end`), reviewed PASS (28/28 mutants).
- #168: the testing tools (D168.1, 6a5f2db on main), reviewed PASS-WITH-NOTES (all fixed), 119 of 119 mutants
  killed. The experiment `devtools-168` PASSES 40 checks live (a landmark's roof and the river landed off, real
  F6/Tab/F7): `unreal\Saved\Vuckfield\experiments\devtools-168\overlay-new-town.png`. No camera file (no look
  changes). UNVERIFIED in a check: the next -Full runs its selftest. Usage posted on #168.
- On `wip/unreal-hedges-tilem` (4bd2018), not on main: `cameras.py` counts `hedges.glb` as solid (#158) and
  `use_water` sets `TileM` from `files.water.flow.normal_tile_m` (#156); 9 of 9 mutants killed; said on both.

## Done earlier (sessions 4-23; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4)
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS; #158 answered (`hedges` into cameras.py's solids).
- 21-22: #159's PCG prototype works (6a1cb39, `pcg-159b`); #156: D156.1 (SLW), COLOR_0 linear, M_Water; -Quick e29ad25.
- 20: the -Quick on 31b95c1 PASS; #128's pin reviewed (FAIL, then PASS-WITH-NOTES) on wip/unreal-149; #155 (D155.2).
- 19: the -Full on 9223d56 PASS; #128 found (D128.1's pin on the wip); #149 (D149.1) on the wip; #146 closed. 4-18:
  checks PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. Push `wip/unreal-hedges-tilem` (4bd2018): the reviewer (town's and textures' side: #158, #156), rebase, the full
   pytest, push, before the pause's -Full and before town's hedges are shot. Not a pipeline input: no queue.
2. The pause's -Full (the coordinator calls it): D108.12's verdict on #108, the selftest's verdict, the pairs.
3. #157's car stand-ins once buildings' `cars.json` is on main (their kerb placer: a re-review pending). #158's 4
   distinct crown textures (97 MB over 11 regions) could be deduplicated on import. M_Water's `Strength` on
   `T_water_N` once it lands. The owner's look at the moving river (speeds, the ponds' pulse) is theirs.
4. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content` names their folders;
   fill sources.md's rows (D155.2); commit or undo what the owner's editor changed in tracked files (the uproject,
   Config) before the next check's rebase. #155 closes when the rows are filled.
5. #159's next slice (a real tuft, the density channel: textures' TEXCOORD_1); #160, #161 design. (#128 and #149
   are closed; #156 stays open for textures' `T_water_N` and the tile.)

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches;
  `wip/unreal-149` and `wip/unreal-156` are now merged and can go with them (`wip/unreal-168`: merged, deleted).
