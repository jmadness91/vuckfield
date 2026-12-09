# Lane: unreal

Last updated: 2026-12-09 (session 9, paused by the owner)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- PAUSED (owner, 2026-12-09): no check runs until the next session. Main is verified in Unreal up to 3069c77 (#76,
  #51, #64, the map check; STATE.md, "Unreal check"). UNVERIFIED after it: buildings' #78 (212610c..f458d11), town's
  #19 step (a) (9e09af0, 75a278f, D77), and anything pushed during the pause. The next check is full anyway after
  23:43 on 2026-12-09 (24 h, D57).
- How to run and record a check: `unreal\Scripts\build_headless.ps1 -Changed` after rebasing. Launched from Claude
  Code as a background command, give it a timeout over the run's length (6000000 ms), not the 10-minute default.
  Message the coordinator before launching: the textures lane's previews and a Blender renderer share the PC.
  - Copy the last run's `screenshots\` to `before-<sha>\` first (a copy, never a move: D57 carries world shots).
  - Record in STATE's "Unreal check": regions re-checked/carried and (D57) world walks and viewpoints re-done/carried.
  - If the script's parent dies (a coordinator restart kills background parents) the editor runs on: wait for it to
    exit, read `automation.json`, then `check_plan.py record` by hand (it refuses a stale or failed run).
  - Owner pairs: `compare_shots.py` into `unreal\Saved\Vuckfield\pairs\<name>\` with a `captions.txt`.
  - Close views: `experiment.ps1 -Level world -Camera "id=x,y,z,pitch,yaw"` (world cm: x = (E - 547400) * 100,
    y = (120750 - N) * 100, z = AOD m * 100; yaw 0 east, 90 south). Shoot any "before" on the old level BEFORE the
    check that rebuilds it; shoot its "after" with `-CamerasFrom <before>\spec.json` (the same cameras, exactly).
    Afters and new befores can share one editor run (`pending-scripts\afters9.ps1` splits the befores' spec out).
  - Pick cameras with `python -I unreal\Scripts\pick_cameras.py <id>=way:<osm id>[+<id>] | <id>=bng:<E>,<N>`; an
    eye-from/look-at camera with its sight test: `pending-scripts\cams19a.py` pattern.
- Don't run the full pytest during a check (it slowed one from ~34 to 46 min). Run it before, or after the pipeline
  step only the tests the change touches.
- Befores waiting for their afters, on 3069c77's world level: `experiments\before-19a-3069c77\` (town's #19 step (a):
  7 eye cameras, 3 from above, the west-park viewpoints rocks-road and school as world cameras; 12 in all).
- Time budget: a full check with every glb re-imported took Unreal 62.4 of the automation's 90 min (3069c77).

## Done this session (9)
- Landed the map check (`wip/unreal-normals`) on main as 91b0801: rebased from the scratch worktree; pytest there
  575 passed, the 3 build-dependent ones passed in the lane worktree; check.py OK.
- Check of 3069c77 (textures' #76 D76; town's ada10cd #51/#64 D75, c66d47e; the map check): PASS, full, all 9
  re-checked with their 31 walks, world 30/30 and 14/14, 71.6 min (pipeline 9.2, Unreal 62.4). The map check's first
  real run: no unmapped, untiled or mismatched slot in any region (clad facades MIRRORED in v pass as tiled).
- Import time (#76's question): buildings.glb 98.2 -> 107.9 s in all (Interchange), whole slot 192 -> 202 s over
  the same 8 regions; identical maps compile once (DDC). The extra 22 min of the run: re-importing all 115 glbs
  (+8.3, a one-off) and the full mode's region walks (+13.8). Disk: each region holds its own ~85 MB of maps
  (`T_*.uasset`, ~760 of 934 MB). Scripts: `pending-scripts\buildtimes.py`, `bslot.py`, `phases.py`.
- Pairs `walls-76-3069c77\` (13) and `crossing-station-51-64-3069c77\` (5), captions. No seam every two storeys on the
  clad houses; #80, #83, #84 marked where they show. c64-platform-east-south's camera stands inside a crown.
- Befores for town's #19 step (a) (above), shot in the afters' editor run.

## Done earlier (sessions 4-8; detail in this file at 0eb56c7 and 1207d0c)
- Checks PASS from 20cd5dd to 01a4fd5 (STATE). Built `pick_cameras.py` and `experiment.ps1 -CamerasFrom`; fixed #16,
  #38 (D55), #33, D57's partial checks; #29: the smudge is distance-field AO alone (D36 stays). #78 traced to vertex
  normals facing into the house (buildings fixed it in 212610c..f458d11, unverified in Unreal).

## Next
1. Next session: one check of main as it is then (#78, #19 step (a) and whatever the lanes pushed during the pause;
   full after 23:43 on 2026-12-09). Then afters by `-CamerasFrom before-19a-3069c77\spec.json` (r19-london-rd-eye
   is now a control: 75a278f dropped London Road), and an after for #78 (3 Shepherds Way's dark line: experiment
   `shep78`'s camera). Message the coordinator before each launch.
2. Re-place c64-platform-east-south (inside a crown) with pick_cameras if #64's hump needs a view: the five views
   show none.
3. Cross-region texture dedupe (one shared texture folder): not for import time (+10 s); only if disk (~85 MB a
   region) or the world level's texture memory becomes a problem. No streaming-pool warnings so far (pool 1000 MB).

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge from LIDAR, OSM landuse, or Sentinel-2 imagery (a new source)?
- #62: does the black past a region level's edge matter (check levels only)?
