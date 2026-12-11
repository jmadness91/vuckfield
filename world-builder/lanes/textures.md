# Lane: textures

Last updated: 2026-12-11 (session 9)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours) and
`tools/fetch_textures.py`, which surface gets which texture (walls by building kind, roofs' coverings, ground, roads,
paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the
coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`,
committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- #106 (D106.1) on main as 045b912 (closed), UNVERIFIED in Unreal: a gable that houses share (#96: `Wing.shared`, set
  by `shared_gable`) counts its courses down from its ridge, so they meet across the party walls; every other roof
  keeps #95's whole course at its eaves. Cameras `106-courses.json` (5 party walls that were 0.37-0.50 of a course out).
- #127 step 2: the materials, the kerb and their UVs are built and tested on `wip/textures-127b` (not on main):
  - photos.py pins ambientCG Asphalt031 (footway, 1 m), Poly Haven concrete_pavement_02 (450 mm flags, 2.7 m) and
    gravel_ground_01 (path, 3 m). The sets are in the session scratchpad only (`textures-s9\cand\`), not data/cache.
  - textures.py: FOOTWAY/PAVING/PATH tiles; the drawn kerb (`_kerb`: 915 mm units, joints, arris, darker foot;
    photographic with the flags); `rim_starts` and `kerb_uv` (u along each rim chain, v down from the top); the
    markings' material (step 4). ground.py: `footway_colours` (wear, its own seed). Tests on synthetic pieces.
  - Town's `paved_by` (`wip/town-127`, 29e7993) is in the queue after #106. The hand-over is settled on #127 (comments
    7606659682 and 7607723875): `PAVED_MATERIALS[piece]`, `SKIRT_MATERIALS[(side, piece)]` -> kerb, kerb, path for
    footway, paving, path on both sides; the 8 m shop rule; rule 5 (country paths are `path`) in step 2.
  - Previews (Blender; every pavement re-textured whole, before the split): `textures-s9\r127b\{footway,paving}\pairs\`.

## Done this session
- #106: first rule (every roof from its wing's ridge) reviewed PASS-WITH-NOTES; the reviewer measured that it cost
  every unshared roof its whole eave course (85 % of eave length, 71.7 -> 10.1 %). Reworked as the hybrid: round 2
  PASS-WITH-NOTES, notes fixed. On inputs captured again with the flag (`textures-s9\scripts\cap106.py`): one-plane
  party walls within a tenth of a course 65.4 -> 99.5 % (868, none worse); unflagged roofs bit-identical. 16 of 16
  mutants killed. Gate on dd94cef + docs: 11 regions in 8.4 min, pytest 1636 passed in 11.4 min. Blender pairs of the
  five cameras, main against the gate build: `textures-s9\r106\final\pairs\` (each seam gone).
- #127: interface proposed and answered on the issue; step 2's materials on the wip branch (above).

## Next
1. #127 step 2 push, after town's `paved_by` lands:
   - rebase `wip/textures-127b` onto main. Drop its provisional `streets.surface_mesh` change.
   - In town's `_skirt` (used by `surface_mesh` and `paved_meshes`): OR `textures.rim_starts(rim, tv, sharp)` into
     `sharp`, and return `textures.kerb_uv(local, upper, lower)`. Callers take the uv in place of `_skirt_uv(sv)`.
     `textures-s9\scripts\patch127b_streets.py` is a start; it needs updating for both call sites.
   - Set `PAVED_MATERIALS` and `SKIRT_MATERIALS`, and `meshes.ROAD_MATERIAL["footway"] = "footway"` (footbridges).
   - Put the three sets in data/cache/textures with the push (every worktree rebuilds: say so in the queue).
   - Move the readers of `M_paving` to every paved piece's material (`streets.SURFACES`): test_pipeline 172-177,
     test_floors 425, test_trees 247, test_world 821, test_streets 1145 (`textures-s9\scripts\patch127b_tests.py`).
     Ask the unreal lane, through the coordinator, about `unreal/Scripts/pick_cameras.py:255`.
   - Fix textures.py's two comments on roof v (lines ~48 and ~534, D106.1). Consider keying `textures.CODE_KEY` on
     the AST, as `inputs.py` does (the reviewer's note: a comment edit now remakes every map, #135).
   - Camera file `127-paving.json`: High Street flags, a residential footway and kerb at eye level, a country path.
2. #127 step 3 (the flags' UVs along the kerb, `paving` pieces only); step 4 (markings: town's triangles, the
   material is ready on the wip).
3. #100, #93. Owner answers on #114, #112, #113.
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.
  Session 9's scripts (the `textures-s9\scripts\` named above) are on branch `wip/textures-s9-scripts`, `wip-textures-s9/`.

## Known, not fixed
- #106: on a shared gable each slope's eaves end in a part course (0 to one gauge). Real roofs set out from a whole
  eave course. Revisit if the owner sees it. Three walls within 1 degree got worse; one pair #96 did not share, and
  three shared walls 5-7 mm apart in height, stay over a tenth of a course.
- #125: a corrupt cache entry is read until deleted by hand (it fails loudly when decoded); entries of renamed
  materials stay; in-process builds (conftest's, tools/street_ground.py) still make maps in memory. Deleting
  `build/textures` is always safe (the next build remakes it, about 70 s). #135: a remade entry can differ by a level.
- Ground: the outer ring's grass is 4x larger (invisible past 5 km); the surround has no woods or fields of its own;
  the regions fade to countryside over the last 30 m at the world's edge. `build changed` does not rebuild the
  surround: after a ground change, `python -m vuckfield surround` (30 s; an old surround draws the same).
- #107: brown litter patches under single trees in a clearing are rough grass now; sunlit litter reads orange (#114).
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots; about 1 % of open eave
  length starts mid-course; 423 mortared cap ends. Cap tests cannot see closing faces drawn on inner edges (#123 review,
  N14).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m); 33 m^2 clad below the first floor.

## Blocked / waiting on user
- #114 the ground batch and the woods' floor (Unreal pairs and three options posted 2026-12-10); #112 slate ridges grey or
  red; #113 tile-hanging's painted shadow.
