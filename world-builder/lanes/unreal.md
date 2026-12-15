# Lane: unreal

Last updated: 2026-12-15 18:10 (session 30 handoff: #159 D159.3 and #185 on main as 125c37f; the pause's -Full PASS)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 125c37f** (full, 2026-12-15 17:17-17:58, 40.2 min). #176 stays open until the owner opens
  the editor with no SM6 toast. The owner walks `L_uckfield` (and adds Fab packs, D155.2) in this worktree's project
  between checks: `tasklist` before any launch.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Keep alive in the foreground with `unreal\Scripts\waitfor.py LOG ^AUTOMATION 160`
  (165 s chunks at most); a Monitor on the run log sees nothing until the end (it is written at the end).
  Phases: `unreal\Scripts\phases.py` on a copy of `Saved\Logs\Vuckfield.log` (each level's BUILD line gives its
  seconds). List the PC's Python jobs (`Win32_Process` command lines) at launch; to sample them through a run,
  `sample_jobs.ps1` on `origin/wip/unreal-s28-scripts` (every 2 min, run in the background, stop it after).
  - Tier 2 `-Quick`: world level, nearby viewpoints, 150 m walk. 14.6 min on 3d87dc9 (pipeline 12.2, all 11 rebuilt).
  - Tier 3 `-Full`: the Unreal step 39.7 min on 125c37f and 39.4 on 5a70592 (lanes paused; levels + world 13.0,
    shots 4.1, walks 21.9); 42.8 on 7f5a5d2 under load. A run prunes old import folders at its end.
  - New bytes: the run log's `new bytes since <sha>` (#146). The diff: quarter size, a view past 1.0 % of pixels.
  - A flagged region view: read it against its world twin (its line in report.txt).
  - The landmark roads' red (High Street, Nursery Lane) is #27's highlight, not a fault.
- Camera files: `world-builder\cameras\<issue>-<slug>.json` (`cameras.py check <file>`); done: `cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off; after it, the editor runs on: wait for it to
  exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- **The testing tools (#168, D168.1)** in any Play of the editor (never a cooked game, never a check's own Play):
  the overlay (top right: BNG, grid ref, lat/lon, ground and eye m OD, bearing, Unreal xyz, level, region, build).
  **F6** hides it; **F7** copies the view; **Tab** the travel list. Console: `py vf.py help`. The build line reads
  the level's own stamp (D168.2).
- **Experiments that save** (`experiment.ps1 -Reload <mesh path text>`, #185): it saves the level; the next check
  rebuilds it. A state set on a placed actor is proven only when read back after a save and a load.

## Done this session (30)
- **#159's (b) slice, D159.3, on main as 125c37f** (with #175's M_Water Default Lit and #157's tyres at D157.6's wheel
  points): the graph's second ray (an untagged WorldStatic object query: cars and trunks, instanced and WorldDynamic,
  are not covered), water solid to object queries alone, the terrain's grass channel asserted (the index reported
  only: the editor reads [2, 2, 1]). Reviews rv159c and rv157w PASS-WITH-NOTES, notes fixed; mutants R1-R4, X2 killed.
  Textures told on #159 (the vertex rule now, except beside water and under cars); buildings on #157.
- **#185 settled, fixed in the same push, closed:** `AStaticMeshActor` sets `bUseDefaultCollision`, and each
  register (a load included) puts the mesh's BlockAll back; `solid_to_queries` clears it first. Experiment
  `reload-185` (33 s): the water holds through a save, a load and Play; a control set the old way does not.
- **-Full on 125c37f: AUTOMATION PASS** (17:17-17:58, 40.2 min), recorded. Pairs 172-drive-pavers and 177-car-parks
  PASS as meant; a CHECK for town on #177 (hedges stand inside car parks).

## Done earlier (sessions 4-29; detail in this file at f242751, d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d, 1deee90, cdd55dc, 430a872, 43310ad)
- 29: -Quick 3d87dc9 PASS; #159 (b) proven in the editor (`pcg-159b2`); #185 opened.
- 28: #176 (D176.1, 2048bfb: VSMs off), -Full 7f5a5d2 PASS (43.3 min, D108.12 kept under load).
- 27: #175 (5a70592: materials.clear repeats UE 5.8's half-deleting call), -Full 5a70592 PASS (the clean baseline).
- 26: -Quick f9847c4 PASS; #157's car stand-ins (e8f84b3, D157.4: parked.py, M_Car, the verifier's ground trace).
- 25: cameras see hedges; M_Water's TileM (#156); D168.2 build stamp; `--pid` on `check pipeline` (D108.12).
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. **#159: the second ray misses cars and trunks** (instanced with BlockAllDynamic, WorldDynamic; PCG's World Ray Hit
   Query is an object query for WorldStatic). Either make the instanced cars and trunks WorldStatic (check the
   walker and the verifier's ground trace still read them), or have the ray also ask for WorldDynamic. Settle it in
   the editor (an experiment) before an assert gates on it.
2. **A check that reads a saved level back:** after the levels are built, load one again and read its water with
   `solid_to_queries_alone` (#185's lesson). Untested from review rv159c: R10 (`_steps`' reload branch) and P1-P3
   (`experiment.ps1`'s `-Reload` handling).
3. **TYRE_GROUND_M** stays 0.15 (the brief). Measure it on 125c37f's build (#177 is in: the car park's twisted bay
   read 7.5 cm on 3d87dc9) with scratch `tyres.py` rebuilt from `cameras.Scene` plus the landmark roads as ground;
   0.03 if the worst is under it.
4. M_Water's last cosmetic warning (`No inputs to Single Layer Water Material`, once while budletts' water saves).
5. The pig-and-butcher smear: experiment `smear-pig` moved nothing (hedges, crowns, DFs, `r.Lumen.TraceMeshSDFs=0`);
   next a closer camera on the valley (buildings' geometry?).
6. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content`.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (old) waits on the owner; `wip/unreal-149`, `-156`, `-hedges-tilem`, `-s25`,
  `-168b`, `-159b`, `-159c`, `-wheels` are merged and can go with it.
