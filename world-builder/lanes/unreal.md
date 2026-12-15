# Lane: unreal

Last updated: 2026-12-15 16:05 (session 29 handoff: -Quick on 3d87dc9 PASS; #159 (b) proven in the editor, on wip)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to 3d87dc9** (quick, 2026-12-15 15:35-15:49, 14.6 min; full up to 7f5a5d2). Nothing of
  session 29's code is on main: three WIP branches wait (Next 1). #176 stays open until the owner opens the editor
  with no SM6 toast. The owner walks `L_uckfield` (and adds Fab packs, D155.2)
  in this worktree's project between checks: `tasklist` before any launch.
- Check tiers (D89). Run as a background PowerShell command with a 7,200,000 ms timeout: `Push-Location <worktree>;
  & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 | Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\
  run-<sha>.log; Pop-Location`. Keep alive in the foreground with `unreal\Scripts\waitfor.py LOG ^AUTOMATION 160`
  (165 s chunks at most); a Monitor on the run log sees nothing until the end (it is written at the end).
  Phases: `unreal\Scripts\phases.py` on a copy of `Saved\Logs\Vuckfield.log` (each level's BUILD line gives its
  seconds). List the PC's Python jobs (`Win32_Process` command lines) at launch; to sample them through a run,
  `sample_jobs.ps1` on `origin/wip/unreal-s28-scripts` (every 2 min, run in the background, stop it after).
  - Tier 2 `-Quick`: world level, nearby viewpoints, 150 m walk. 14.6 min on 3d87dc9 (pipeline 12.2, all 11 rebuilt).
  - Tier 3 `-Full`: 39.9 min on 5a70592 (nothing rebuilt, lanes parked; levels + world 12.3, shots 4.2, walks 21.9);
    43.3 on 7f5a5d2 under load. A run prunes old import folders at its end.
  - New bytes: the run log's `new bytes since <sha>` (#146). The diff: quarter size, a view past 1.0 % of pixels.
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

## Done this session (29)
- **-Quick on 3d87dc9: AUTOMATION PASS** (15:35-15:49, 14.6 min; #174, #171, D157.6), recorded (f217e5a). Pairs
  157-wheel-points, 171-recreation-grounds, 174-drive-tops all as meant; 171's 05 a CHECK for textures.
- #159 (b) built, reviewed twice (rv159b FAIL: the UV rule; r2 PASS-WITH-NOTES), mutants 34+55+8+3 killed bar the
  equivalents; the experiment proves the second ray. #175's M_Water warnings and `_instanced`'s tests (7/7). #157's
  wheel points (5/5). All on WIP branches (Next 1-2). #185 opened.

## Done earlier (sessions 4-28; detail in this file at f242751, d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b, 96bf77f, 4ec9707, 4b6a85e, b5f1b68, 585b4bf, e05e237, 064b070, 88606ab, da68ad4, 07f256d, 1deee90, cdd55dc, 430a872)
- 28: #176 (D176.1, 2048bfb: VSMs off), -Full 7f5a5d2 PASS (43.3 min, D108.12 kept under load).
- 27: #175 (5a70592: materials.clear repeats UE 5.8's half-deleting call), -Full 5a70592 PASS (the clean baseline).
- 26: -Quick f9847c4 PASS; #157's car stand-ins (e8f84b3, D157.4: parked.py, M_Car, the verifier's ground trace).
- 25: cameras see hedges; M_Water's TileM (#156); D168.2 build stamp; `--pid` on `check pipeline` (D108.12).
- 24: D108.12 (build_headless records its step); #168's testing tools (D168.1), experiment `devtools-168` PASS.
- 23: M_Water reviewed and on main (2b2437b), its -Full PASS. 21-22: #159's PCG prototype works; #156 D156.1, M_Water.
- 19-20: -Full 9223d56 and -Quick 31b95c1 PASS; #128 (D128.1's pin), #149 (D149.1), #155 (D155.2). 4-18: checks
  PASS from 20cd5dd on; #136, #138, #139, D89 tiers, D90, pick_cameras, experiment.ps1, D57, #29, #121, #122.

## Next
1. **Land #159's (b) slice, D159.3** (claimed on #159; textures waits on it to relax D159.1 to the vertex rule).
   `wip/unreal-159b` (5aba50a; plus d9d946b #175's M_Water Default Lit and `_instanced`'s tests). Reviewer rv159b-r2
   PASS-WITH-NOTES, its condition the experiment, now run (`pcg-159b2`, on #159): (b) works (90,112 cards to 74,909,
   every one on the ground; `over` 11 of 78,109), cards NO_COLLISION. **Before landing:**
   - the terrain reads `ground_uvs` **[2, 2, 1]** (lightmap index 1, the grass channel): change the UV rule to
     `ch < n <= built_into` and report the index only (lighting is dynamic); fix the verify and importer tests; and
     the reviewer's two engine readings and mine were all wrong here (lessons, s29);
   - #185 (opened): the saved level's water read BlockAll on load. Settle it (an experiment's first step) before
     D159.3's water lands; set collision through a Custom profile if it is real;
   - D159.3's text from scratch `unreal-s29\d159_3.md` (gone with the scratchpad: rewrite from #159's comments), its
     Measured from #159; "Superseded in part by D159.3" under D168.1; drop the WIP's lessons commit 142f799 (already
     on main as this handoff's) when squashing; reviewer on the delta, full gate, push, tell textures on #159.
2. **#157's wheel points**, `wip/unreal-wheels` (0b90a83, mutants 5/5): tyres at `half_wheelbase_m`/`half_track_m`.
   TYRE_GROUND_M: measured on 3d87dc9's build (scratch `tyres.py`): drive 2.6 cm, kerb 1.4 with the landmark roads
   as ground (4.3 on `cameras.Scene` alone), car park 7.5 (#177's twisted bay). Read the landmark roads (regions'
   `highway=*` landmarks) as ground in the built test, then 0.03 once #177 lands; reviewer; land with item 1.
3. The pig-and-butcher smear: experiment `smear-pig` (after 3d87dc9's -Quick) moved nothing: hiding hedges or
   crowns, no DF on buildings, `r.Lumen.TraceMeshSDFs=0`, all three: the roof and valley boxes within 0.4 luma of
   base. Not hedges, leaf cards or distance fields; next a closer camera on the valley (buildings' geometry?).
4. After the owner adds Fab packs (#160, #161): `git status --short --ignored unreal/Content`.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54 (woods and fields past the edge) and #62 (does the black past a region level's edge matter?).
- #118: `origin/wip/unreal-normals` (old) waits on the owner; `wip/unreal-149`, `-156`, `-hedges-tilem`, `-s25`,
  `-168b` are merged and can go with it.
