# Lane: unreal

Last updated: 2026-12-09 (session 10, ended at the owner's call: checks too slow for the lanes' pace)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Main is verified in Unreal up to e72882f (STATE.md, "Unreal check"). The next session starts with #103 (check
  tiers) and #102 (full-precision UVs); the check after #102 is full and re-imports everything.
- How to run and record a check: `unreal\Scripts\build_headless.ps1 -Changed` after rebasing. Launched from Claude
  Code as a background command, give it a timeout over the run's length (6000000 ms), not the 10-minute default.
  Message the coordinator before launching: the other lanes' Blender previews share the PC.
  - Copy the last run's `screenshots\` to `before-<sha>\` first (a copy: D57 carries world shots). 25 such copies
    now hold 6.1 GB of `unreal\Saved\Vuckfield` (9.1 GB): prune the old ones.
  - Record in STATE's "Unreal check": regions re-checked/carried and (D57) world walks and viewpoints re-done/carried.
  - If the script's parent dies (a coordinator restart kills background parents) the editor runs on: wait for it to
    exit, read `automation.json`, then `check_plan.py record` by hand (it refuses a stale or failed run).
  - Owner pairs: `compare_shots.py` into `unreal\Saved\Vuckfield\pairs\<name>\` with a `captions.txt`.
  - Close views: `experiment.ps1 -Level world -Camera "id=x,y,z,pitch,yaw"` (world cm: x = (E - 547400) * 100,
    y = (120750 - N) * 100, z = AOD m * 100; yaw 0 east, 90 south). Shoot any "before" on the old level BEFORE the
    check that rebuilds it; its "after" with `-CamerasFrom <before>\spec.json`. One afters run can also shoot the next
    batch's befores and split them out (`pending-scripts\afters10-14.ps1`).
  - Sight-test given cameras on the meshes, not pick_cameras' box grid (lesson 2026-12-09): `pending-scripts\
    checkcams.py <file>` (eye in a crown or a house, what the axis meets), `cams91.py` / `cams94.py` (to a target),
    `cams7981_lib.py` (the shared test), `cam80tc.py` (re-place a camera to see a given wall).
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 and check.py; real-data tests failing on a
  stale build/ don't gate them; never rebuild build/ just to push (coordinator). No full pytest during a check.
- Befores waiting for their afters (shoot them with `-CamerasFrom <dir>\spec.json`):
  - `experiments\before-89-57152eb\` (8, town's #89 pavement ends; the level lacks #75, so pairs show both);
  - `experiments\before-ground-e72882f\` (10, textures' ground batch).

## Done this session (10)
- Seven Unreal checks, 7 commits of verdicts and pairs (0123eb0 .. 6556749 and this handoff):
  - d01a57c (#78, #19 (a)) PASS;
  - 946da0e (#87, #85, #79, #81) PASS;
  - 5886c88 (normals, batch 2 + #88, forge-rise, #92) FAIL on forge-close's manifest box alone. The cause: unused
    glb vertices, which build.py's bounds counted; town fixed it;
  - 57152eb (bounds fix, #91) PASS;
  - e72882f (#75, #94, #95) PASS: region import 16.4 min with the new roof maps, the map check clean.
- Pairs with captions in `unreal\Saved\Vuckfield\pairs\`:
  - `roads-19a-d01a57c`, `walls-78-d01a57c` (3 Shepherds Way's line gone);
  - `roofs-79`, `steps-81`, `pavements-85`, `landings-92-946da0e` (two still shots of each tread: no flicker);
  - `forge-rise-join`, `walls-80-83-84`, `landings-92-5886c88`;
  - `doors-91-57152eb` (03 hempstead 438332788 unchanged: buildings to check);
  - `sills-94`, `roofs-95`, `kerbs-75-e72882f`.
- About 120 befores shot for the other lanes, all sight-tested on the meshes; 2 re-placed.
- Issues: opened #102 (half-precision UVs) and #103 (check tiers); commented #67 (paving folds at two flights), #78.
- Lessons: unused vertices and the bounds check; sight-test cameras on the meshes.

## Done earlier (sessions 4-9; detail in this file at 0eb56c7, 1207d0c and 0123eb0)
- Checks PASS from 20cd5dd to 3069c77 (STATE). Built `pick_cameras.py` and `experiment.ps1 -CamerasFrom`; fixed #16,
  #38 (D55), #33, D57's partial checks; #29: the smudge is distance-field AO alone (D36 stays); the map check
  (91b0801); each region holds its own ~85 MB of maps.

## Next
1. #103: a quick per-batch check tier and a full daily one, with cameras committed with each change and befores and
   afters in one editor run. Where the time goes is in #103 and in this session's final report.
2. #102: `_prepare_mesh` sets LOD0's `use_full_precision_u_vs`, with a test, and a map-check assert if cheap. Then a
   full check: confirm the surround shows its texture and COLOR_0 vertex colours show.
3. Afters for `before-89-57152eb` (#89) and `before-ground-e72882f` (ground batch) when they land on main.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (first #102: the surround's one flat colour is half-precision UVs).
- #62: does the black past a region level's edge matter (check levels only)?
