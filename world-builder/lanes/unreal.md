# Lane: unreal

Last updated: 2026-12-09 (session 10)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Main is verified in Unreal up to 57152eb (STATE.md, "Unreal check"). Next: #75 (956e764), #94, #95, #89 when the
  coordinator says go; no editor run until then. Full if it starts after 23:43 on 2026-12-09 (24 h, D57).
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
    Afters and new befores can share one editor run (`pending-scripts\afters10.ps1` splits the befores' specs out).
  - Pick cameras with `python -I unreal\Scripts\pick_cameras.py <id>=way:<osm id>[+<id>] | <id>=bng:<E>,<N>`; an
    eye-from/look-at camera with its sight test: `pending-scripts\cams19a.py` pattern. Its grid fills each triangle's
    box with its top, so it can call a clear line blocked: confirm on the real triangles (`pending-scripts\ray80.py`,
    rays up and round a camera show one inside a house; `cam80tc.py` re-places one to see a given wall). The mesh
    sight test for given cameras is `pending-scripts\cams7981.py` (`cams7981_lib.py`; `hit92.py` names the first hit).
- Don't run the full pytest during a check (it slowed one from ~34 to 46 min). Run it before, or after the pipeline
  step only the tests the change touches. Docs-only pushes (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 and
  check.py; real-data tests failing on a stale build/ don't gate them, and never rebuild build/ just to push (coordinator).
- Befores waiting for their afters (shoot the afters with `-CamerasFrom <dir>\spec.json`): on 5886c88's level
  `experiments\before-94-5886c88\` (6, door sills to the paving), `before-95-5886c88\` (10, textures' roofs batch 3),
  `before-75-5886c88\` (16, town); on 57152eb's `before-89-57152eb\` (8, town's pavement ends; it lacks #75, so the
  next pairs show #75 and #89 together). Camera scripts: `pending-scripts\cams91.py`, `cams94.py`, `checkcams.py`.
- Time budget: a full check with every glb re-imported took Unreal 62.4 of the automation's 90 min (3069c77).

## Done this session (10)
- Check of d01a57c (#78, #19 step (a)): PASS, changed mode, all 9 re-checked, world 30/30 and 14/14, 37.8 min
  (pipeline 0.1, Unreal 37.7). Recorded and pushed as 0123eb0.
- One experiment run (12:28-12:32): #19 (a) afters, #78 afters, and the befores above. Pairs `roads-19a-d01a57c\` (12)
  and `walls-78-d01a57c\` (5), captions. 3 Shepherds Way's dark line is gone in all five views. #19 (a)'s cost shows on
  Rocks Road W (01, 02: the pavement on the bank, the grass in a sawtooth through its edge; #85).
- Befores for #79/#81 on d01a57c's level (10, all clear as given on the meshes). Check of 946da0e (#87, #85, #73's
  tests, #79, #81): PASS, changed, all 9, world 30/30 and 14/14 (walks as on d01a57c), 46.2 min (pipeline 8.8, Unreal
  37.4). Afters in one run, every camera twice: pairs `roofs-79-`, `steps-81-`, `pavements-85-`, `landings-92-946da0e\`.
  #92: no flicker between two still shots at the bottom treads (max 12 of 255); the paving crosses some treads in clean
  lines, and at harlands 454072659 it lies 0.35-0.5 m over the door's foot.
- Check of 5886c88 (normals, batch 2 + #88, forge-rise, #92): FAIL on one check, forge-rise's landmark_forge-close
  234.5 cm off its manifest box (28 unused vertices, 4.6 m west; 204 geometries carry unused vertices, only this one
  past 25 cm). All else PASS, 10 regions, world 38/38 and 17/17; 54.1 min. Afters on its level: `forge-rise-join-`,
  `walls-80-83-84-`, `landings-92-5886c88\`, and the befores above (one run, 66 cameras).
- Re-check of 57152eb (town's bounds fix, #91): PASS, 10 regions, world 38/38 and 17/17, forge-close 0.3 cm; 54.5 min.
  Main verified up to 57152eb. #91 afters: `doors-91-57152eb\` (03 hempstead 438332788 unchanged: buildings to check).

## Done earlier (sessions 4-9; detail in this file at 0eb56c7, 1207d0c and 0123eb0)
- Checks PASS from 20cd5dd to 3069c77 (STATE). Built `pick_cameras.py` and `experiment.ps1 -CamerasFrom`; fixed #16,
  #38 (D55), #33, D57's partial checks; #29: the smudge is distance-field AO alone (D36 stays). #78 traced to vertex
  normals facing into the house. Session 9: the map check (91b0801); #76's import time is +10 s (the DDC compiles
  each shared map once); each region holds its own ~85 MB of maps.

## Next
1. On the coordinator's go: shoot the batch's befores on the current verified level first (if the lanes sent cameras),
   then the check (full after 23:43 on 2026-12-09), then the afters by -CamerasFrom of the befores above.
2. Re-place c64-platform-east-south (inside a crown) with pick_cameras if #64's hump needs a view: the five views
   show none.
3. Cross-region texture dedupe (one shared texture folder): not for import time (+10 s); only if disk (~85 MB a
   region) or the world level's texture memory becomes a problem. No streaming-pool warnings so far (pool 1000 MB).

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge from LIDAR, OSM landuse, or Sentinel-2 imagery (a new source)?
- #62: does the black past a region level's edge matter (check levels only)?
