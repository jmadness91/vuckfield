# Lane: unreal

Last updated: 2026-12-14 05:55 (session 25: #156/#158/D108.12 on main, 2f324e3; #168's build stamp D168.2 on main)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 2b2437b** (full, 22:13-22:50, 36.4 min). Next: the **-Quick at the coordinator's call**,
  after town's #158 hedges land: it carries 158-leaf-cards.json, 156-water-ripples.json (if textures' T_water_N is
  on main), the hedges' camera file, and the first selftest (36 checks, the 36th D168.2's build stamp). Then the
  pause's -Full: D108.12's trial (Unreal step against 2b2437b's 35.6 min, verdict on #108; dropped at +10 %).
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
    viewport at manual 100 %: its shots match the sharp sessions (`scratchpad\unreal-s19\sharpness.py DIR_A DIR_B`).
  - A flagged region view: read it against its world twin (`scratchpad\unreal-s18\twins.py` on report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json` (`cameras.py check <file>`); done: `cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (D108.10): `check.py`, then `VUCKFIELD_TEST_BUILD=0 python -m pytest -q tests/test_pipeline.py
  tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly` in `pipeline/`.
- **The testing tools (#168, D168.1)** in any Play of the editor (never a cooked game, never a check's own Play):
  the overlay (top right: BNG, grid ref, lat/lon, ground and eye m OD, bearing, Unreal xyz, level, region, build).
  **F6** hides it; **F7** copies the view; **Tab** the travel list. Console: `py vf.py help`. The build line reads
  the level's own stamp (D168.2): a level built before it shows its report's line ("unknown" before #168) until a
  check rebuilds it; an experiment's selftest on such a level fails its 36th check.

## Done this session (25)
- On main (be18542..2f324e3), reviewed PASS-WITH-NOTES (all fixed; 28/31, then 9/9 mutants): cameras.py and
  pick_cameras count `hedges.glb` solid (#158); M_Water's TileM from `normal_tile_m`, float32-tolerant (#156); the
  map check asks M_x for T_x only with a base colour map (textures' normal-only M_water, #156: their step 3 can land);
  `--pid $PID` on `check pipeline` (D108.12); the build-reading flow tests skip a stale nursery-lane (coordinator).
- #168 follow-up (D168.2, wip/unreal-168b 94f562d): the overlay's "build unknown" was a level built before
  6a5f2db. Each level now carries a `VuckfieldBuild` stamp (commit, time); the overlay and the selftest read it;
  `_commit()` reads .git's files when git cannot run. Reviewed PASS-WITH-NOTES (fixed); mutants 17/17, the reviewer's 16/21, the fixes' 5/6 (survivors equivalent).
- #157: answered buildings' pitch/roll (FRotator signs) and asked for `wheels_z_cm` beside `ground_z_cm`.

## Done earlier (sessions 4-24; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d)
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. The -Quick at the coordinator's call: pairs per camera file, `testing tools: PASS/FAIL` (36 checks), the stamp in
   `report_world.json` (`build stamp` ok, `build_stamp` 3 strings). Then the pause's -Full (D108.12's trial).
2. #157's car stand-ins (cars.json is on main, c1f122e): read `wheels_z_cm`, `pitch_deg`, `roll_deg` once buildings
   push them, else stand level on `ground_z_cm`; `check_plan.region_print` hashes cars.json in that push; camera file
   `157-parked-cars.json` (Nursery Lane's drives and kerb, Highlands Car Park).
3. M_Water's `Strength` (0.6) on `T_water_N` at the check that shoots `156-water-ripples.json`. #158's 4 distinct
   crown textures (97 MB over 11 regions) could be deduplicated on import.
4. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content`; sources.md rows (D155.2).
5. #159's next slice (a real tuft, the density channel: textures' TEXCOORD_1); #160, #161 design.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (old) waits on the owner; `wip/unreal-149`, `-156`, `-hedges-tilem`, `-s25` are
  merged and can go with it.
