# Lane: unreal

Last updated: 2026-12-14 11:45 (session 27: the pause's -Full; 7fada0e FAIL (#175), fixed in 5a70592, -Full PASS)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 5a70592** (full, 10:45-11:26, 39.9 min; the Unreal step 39.4, D108.12's clean baseline).
  Next: **D108.12's under-load trial**, the next session's opening -Full with the lanes running (kept if the Unreal
  step stays under 43.3 min; compare by phase, the walks 21.9 are the clean signal). The owner walks `L_uckfield`
  (and adds Fab packs, D155.2) in this worktree's project between checks: `tasklist` before any launch.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Keep alive in the foreground with `unreal\Scripts\waitfor.py LOG ^AUTOMATION 160`
  (165 s chunks at most); a Monitor on the run log sees nothing until the end (it is written at the end).
  Phases: `unreal\Scripts\phases.py` on a copy of `Saved\Logs\Vuckfield.log`; the levels per step:
  `scratchpad\unreal-s19\levels_split.py`. List the PC's Python jobs (`Win32_Process` command lines) at launch.
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 17.8 min on e29ad25 (pipeline
    14.2 of it, all 11 rebuilt; town-centre 815 s).
  - Tier 3 `-Full`: 39.9 min on 5a70592 (nothing rebuilt): pipeline 0.5, levels + world 12.3 (183 imports), shots
    4.2, walks 21.9. 46.3 on 7fada0e (all 11 rebuilt, pipeline 13.0). A run prunes old import folders at its end.
  - Import minutes per glb: `scratchpad\unreal-s27\glb_slots.py LOG [name]`; world views of two diff reports
    against one baseline: `scratchpad\unreal-s27\cmp_reports.py A\report.txt B\report.txt`.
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

## Done this session (27)
- **-Full on 7fada0e: FAIL** (09:46-10:32, 46.3 min): budletts' M_Water did not compile (two Single Layer Water
  outputs), forge-rise's map check failed on it. All else passed. Opened **#175**.
- **#175 fixed, 5a70592** (PASS on 5a70592): UE 5.8's `delete_all_material_expressions` leaves (n - 1) // 2 of n
  nodes. `vuckfield_ue/materials.py` `clear()` repeats it until the count is 0 (raises on a call that deletes none):
  M_Water, M_Foliage, M_Car, experiment. `water.build()` waits for its shaders (a guard). Review rv175
  PASS-WITH-NOTES, all fixed (forge-rise was a knock-on; the exact delete model; bounded fakes); mutants 13/13.
- **-Full on 5a70592: AUTOMATION PASS** (10:45-11:26, 39.9 min), recorded; main verified up to 5a70592. #157 cars
  36/36 on their ground (worst 0.1 cm), every walk passed (kerb car 8 too); testing tools PASS, stamp 5a70592;
  merged hedges' imports 141 s (747 on f9847c4). Pairs judged: 157-parked-cars, 157-drives, 159-grass-channel as
  meant; 153-storeys 02 as meant, CHECKs for buildings (01, 03, 05-08). Posted on #108 (baseline 39.4), #157 (car
  park bays are grass; a pitched van; town), #153 (the CHECKs), #175 (closed), #164 (hang mutants).

## Done earlier (sessions 4-26; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d, 1deee90, cdd55dc)
- 26: -Quick f9847c4 PASS; #157's car stand-ins (e8f84b3, D157.4: parked.py, M_Car, the verifier's ground trace).
- 25: cameras see hedges; M_Water's TileM (#156); D168.2 build stamp; `--pid` on `check pipeline` (D108.12).
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. D108.12's under-load -Full at the coordinator's call; then budletts' roof-valley smear (pig-and-butcher, in the
   region level too, new since 2b2437b): an experiment hiding hedges / leaf cards, distance fields off. Cosmetic:
   M_Water's 4 rebuild warnings (set Default Lit before `materials.clear`).
2. #159's (b) slice: a second ray without the tag filter drops points whose first hit is not the ground; water blocks
   the graph's trace channel but not the pawn; test 0 cards on anything but terrain (west-park), `grass-high` again.
3. #157 follow-ups: read wheel points from the manifest once buildings publish them (then tighten
   TYRE_GROUND_M to 0.03 m); a test for `_instanced`'s collide flag. #158's 4 crown textures deduplicated on import.
4. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content`; sources.md rows.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (old) waits on the owner; `wip/unreal-149`, `-156`, `-hedges-tilem`, `-s25`,
  `-168b` are merged and can go with it.
