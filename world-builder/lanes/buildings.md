# Lane: buildings

Last updated: 2026-12-10
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 13 handed off (owner's pause). #96 is on main as 9bf467c (D91), UNVERIFIED in Unreal: the next check shoots
  `world-builder/cameras/96-semi-heights.json`'s befores and afters. Next: #81's real-data test (draft ready).

## Done this session (thirteenth buildings session, 2026-12-09/10)
- **#96 (D91, 9bf467c):** houses that roof_pairs groups share one gable (`meshes.shared_roofs`, `roofs.shared_gable`),
  gated on rms (+0.05), a complex gable's move (0.15 m), every party wall (+0.05 m) and, new, a complex roof's
  creases (`SHARED_CREASE_M` 0.3 m, `roofs.crease_length`: 3 roofs drew new caps; 7 houses unshared). Party walls
  within 1 cm 7 -> 890 of 2,055; 1,623 houses in 729 chains; rms worst +0.049; doors 6,181, wall kinds, materials,
  seams (57/57) unchanged; 36 doors move bay (20 on ties, 16 from a moved gable-end split).
  - Review round 1 FAIL (session 12's fixes); round 2 PASS-with-notes. Its notes: crease gate, an explicit `free`
    flag, an off-centre turned-frame test (catches all 5 mutations of the widened box), text corrections.
  - Camera file checked with `unreal\Scripts\cameras.py check`: newtown-518086853 was blocked by the front slope; now
    given as bearing + pitch (same view, clear).
  - pytest 1192 passed, 68 skipped (contract tests skip the pre-rebase build; with staleness bypassed: 62 passed).
- Issues: #105 widened (door read along the run; a moved split must not move it); opened #106 (textures: roof courses
  miss at shared party walls, v from each wing's eave; widened wings start mid-course). Commented #96 (pushed,
  UNVERIFIED). Deleted remote `wip/buildings-96`.
- Session 12 (stopped without handoff): closed #91 and #94; opened #105; re-measured #81: 712 flights, 618 landings,
  21 short, 3 capped at 8 risers down a bank (owner ask in STATE).

## Next
1. **#81's real-data test:** read each sill from the door quad's foot (glbs alone) against terrain.glb on the wall
   and roads.glb READ_M out: doors over STEP_MIN_M with no flight <= `front_steps_none`, no flight at a door not over.
   Draft: `scratchpad\b13\t81_test.py` (helpers `built_doors_over_ground`, `_glb_heights` for test_steps.py) and
   `t81.py` (measure: nursery-lane and hempstead agree exactly with the manifest on e72882f's build).
2. **#41:** measure the two whole-building offsets (town-centre 471248309, 488343698) and the two one-sided trims
   (421838035, 479583825); draw them on a sheet. Then #59, #30.
3. Close #96 on its Unreal pairs; #105 (p3) when slotted.

Helpers in the scratchpad `b13\` (may be gone):
- `buildall.sh CAP [regions]` + `build96.py` (build with building_meshes and shared_roofs inputs captured), `world.py`,
  `pyt.py` (pytest at low priority through `lowprio2.py`).
- On captures (`b13\cap\`): `m13.py` (final #96 numbers), `e13.py` (doors drawn alone vs shared), `ties3613.py`,
  `cx13.py` (complex roofs' new creases/defects), `seam13.py`, `camsame.py`, `man13.py` (manifest vs e72882f's).
- `mut3.py` (mutations of shared_gable against the synthetic tests); reviewer's round-2 scripts in `b13\rev\`.
- Scripts write files through `.py` files run with `-I`: heredocs turned `\b` into a control character again.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield-unreal\build` (main's).

## Blocked / waiting on user
- #81: the 3 flights still capped at 8 risers down a bank end in a block (hempstead 459236798, town-centre 473886971
  and 515082606): keep, or run on to the ground?
- #91: 84 doors now face gardens or yards (their street walls are shared): do they read right?
