# Lane: unreal

Last updated: 2026-12-14 08:50 (session 26: -Quick f9847c4 PASS; #157's car stand-ins on main, e8f84b3, D157.4)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 2b2437b** (full) and **f9847c4** (quick, 06:20-06:55, 34.5 min). Next: the **pause's -Full**
  at the coordinator's call (lanes parked: a clean baseline for D108.12's trial). It carries #157's cars (e8f84b3,
  157-parked-cars.json; town's 157-drives.json; buildings' 153-storeys-over-ground.json) and #158's merged hedges
  if town's D158.3 lands. Watch the cars check ("every parked car drawn on its ground") and the smoke walk past
  nursery-lane's kerb car 8 (0.27 m from the walk line; #157). The owner walks `L_uckfield` (and adds Fab packs,
  D155.2) in this worktree's project between checks: `tasklist` before any launch.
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

## Done this session (26)
- **-Quick on f9847c4: AUTOMATION PASS, QUICK-VERIFIED** (1deee90): 34.5 min; hedges.glb's 820 meshes took ~14 of
  ~27 import minutes; testing tools PASS (36), the D168.2 stamp read back; pairs judged (156 ripples, 158 hedges and
  leaf cards). M_Water's Strength 0.6 kept on T_water_N (#156). #159: (b) the ray filter later, textures' (a) now.
- **#157 on main, e8f84b3 (D157.4): parked cars' stand-ins**, UNVERIFIED in Unreal. `vuckfield_ue/parked.py`: engine
  boxes and cylinders per cars.json row (by name), on buildings' wheel plane (D157.3) turned as UE's FRotationMatrix;
  one actor and one ISM per material a region; M_Car built in Python. verify.py: every car whole, the editor's trace
  under each car's middle within 10 cm of `ground_z_cm` (36/36 within 0.1 cm). cameras.py/pick_cameras see cars as
  solid; check_plan prints cars.json. Camera file `157-parked-cars.json` (5 views). Review rv157 PASS-WITH-NOTES;
  mutants 30/30 and the reviewer's 26/29 (cabin width, `_instanced`'s flag left). Asked on #157 (7691608446):
  buildings, one set of wheel points (tyres -9.1..+13.9 cm off today); town/buildings, kerb cars off walk lines;
  town's 157-drives and textures' 127-paving cameras now meet cars.

## Done earlier (sessions 4-25; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d, 1deee90)
- 25: cameras see hedges; M_Water's TileM (#156); D168.2 build stamp; `--pid` on `check pipeline` (D108.12).
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. The pause's -Full at the coordinator's call: the cars check, `157-parked-cars.json`'s pairs, the smoke walk past
   kerb car 8, budletts' roof-valley smear (lighting), D108.12's verdict on #108.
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
