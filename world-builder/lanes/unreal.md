# Lane: unreal

Last updated: 2026-12-15 13:40 (session 28 handoff: #176 on main, the opening -Full on 7f5a5d2 PASS)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 7f5a5d2** (full, 2026-12-15 12:40-13:23, 43.3 min; the Unreal step 42.8 under load:
  D108.12's trial kept, posted on #108). #176 (D176.1, VSMs off) on main as 2048bfb, no view changed; #176 stays
  open until the owner opens the editor with no SM6 toast. The owner walks `L_uckfield` (and adds Fab packs, D155.2)
  in this worktree's project between checks: `tasklist` before any launch.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Keep alive in the foreground with `unreal\Scripts\waitfor.py LOG ^AUTOMATION 160`
  (165 s chunks at most); a Monitor on the run log sees nothing until the end (it is written at the end).
  Phases: `unreal\Scripts\phases.py` on a copy of `Saved\Logs\Vuckfield.log` (each level's BUILD line gives its
  seconds). List the PC's Python jobs (`Win32_Process` command lines) at launch; to sample them through a run,
  `sample_jobs.ps1` on `origin/wip/unreal-s28-scripts` (every 2 min, run in the background, stop it after).
  - Tier 2 `-Quick`: world level only, viewpoints near the change, 150 m smoke walk. 17.8 min on e29ad25 (pipeline
    14.2 of it, all 11 rebuilt; town-centre 815 s).
  - Tier 3 `-Full`: 39.9 min on 5a70592 (nothing rebuilt, lanes parked): pipeline 0.5, levels + world 12.3 (183
    imports), shots 4.2, walks 21.9. 43.3 on 7f5a5d2 under load (levels + world 15.2, the rest alike). 46.3 on
    7fada0e (all 11 rebuilt, pipeline 13.0). A run prunes old import folders at its end.
  - Lost with the old scratchpads (rewrite when needed): s27's `glb_slots.py` (import minutes per glb) and
    `cmp_reports.py` (world views of two diff reports), s19's `sharpness.py`, s18's `twins.py`.
  - New bytes: the run log's `new bytes since <sha>: ...` (#146). `imports: N imported, M reused` says nothing on a full.
  - The diff compares at quarter size (a view changed past 1.0 % of pixels). Since D128.1 every check pins the
    viewport at manual 100 %: its shots match the sharp sessions.
  - A flagged region view: read it against its world twin (its line in report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json` (`cameras.py check <file>`); done: `cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- **The testing tools (#168, D168.1)** in any Play of the editor (never a cooked game, never a check's own Play):
  the overlay (top right: BNG, grid ref, lat/lon, ground and eye m OD, bearing, Unreal xyz, level, region, build).
  **F6** hides it; **F7** copies the view; **Tab** the travel list. Console: `py vf.py help`. The build line reads
  the level's own stamp (D168.2): a level built before it shows its report's line ("unknown" before #168) until a
  check rebuilds it; an experiment's selftest on such a level fails its 36th check.

## Done this session (28)
- **#176, D176.1, 2048bfb** (PASS on 7f5a5d2): `r.Shadow.Virtual.Enable=0` (SM5, D13; VSMs never ran, only the
  editor's SM6 toast). `test_the_renderer_asks_for_nothing_sm5_cannot_do` (D3D12TargetedShaderFormats or the old
  TargetedRHIs, SM6-only switches in any case, section or device profile); mutants 18/18; mutate.py copies
  `unreal/Config`. Review rv176 FAIL (the 5.8 key) then PASS. Camera file `176-shadows-sm5.json`. #176 open until
  the owner opens the editor with no toast.
- **-Full on 7f5a5d2: AUTOMATION PASS** (12:40-13:23, 43.3 min), recorded (f722b1d); main verified up to 7f5a5d2.
  0 of 144 views over 1.0 % against 5a70592 (#176 drew nothing new). **D108.12 kept** (#108): the Unreal step 42.8
  under load against 39.4 clean; all of it in levels + world (15.2 against 12.3, four region builds beside the
  imports), walks and shots unchanged. Pairs judged: 176-shadows-sm5 as meant; 153-storeys (re-aimed) as meant, 08
  a minor CHECK for buildings (#153). The suggested `check shots` step goes to the coordinator's retro.

## Done earlier (sessions 4-27; detail in this file at f242751, d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d, 1deee90, cdd55dc)
- 27: #175 (5a70592: materials.clear repeats UE 5.8's half-deleting call), -Full 5a70592 PASS (the clean baseline).
- 26: -Quick f9847c4 PASS; #157's car stand-ins (e8f84b3, D157.4: parked.py, M_Car, the verifier's ground trace).
- 25: cameras see hedges; M_Water's TileM (#156); D168.2 build stamp; `--pid` on `check pipeline` (D108.12).
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. **#159's (b) slice** (textures waits on it to relax the triangle rule; textures took D159.2, mine D159.3 or later):
   a second ray without the tag filter drops points whose first hit is not the ground; water blocks the graph's
   trace channel but not the pawn; test 0 cards on anything but terrain (west-park), `grass-high` again.
2. M_Water's 4 rebuild warnings: set Default Lit before `materials.clear` in `water.build()`. Then a test for
   `_instanced`'s collide flag. #157's wheel points from the manifest once buildings' D157.6 lands (then
   TYRE_GROUND_M to 0.03 m). Budletts' roof-valley smear at pig-and-butcher: an experiment (hedges and leaf cards
   hidden, distance fields off) folded into the next check's slot.
3. **The next check: a -Quick carrying town's #174 (ceb0809), textures' #171 and buildings' D157.6**, at the time
   the coordinator names. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content`.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (old) waits on the owner; `wip/unreal-149`, `-156`, `-hedges-tilem`, `-s25`,
  `-168b` are merged and can go with it.
