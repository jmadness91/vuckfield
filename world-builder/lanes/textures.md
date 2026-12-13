# Lane: textures

Last updated: 2026-12-13 (session 11)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours),
`flags.py` (the flags laid along the street, D127.4) and `tools/fetch_textures.py`, which surface gets which texture
(walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the
coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`,
committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- #127 step 3 (D127.4) on main as 621f7a8, UNVERIFIED in Unreal (the next -Quick shoots `127-flags.json`, 6 views,
  with town's `147-high-street-flags.json`). The flags are laid along their street (`flags.py`): town's drawn tops are cut
  where the nearest kerb changes (a mitre at a corner), u along a chain of ways, v out from the kerb, whole flags at
  the 25 m grid (seams in phase). Footway and path tops take planar UVs in world phase. In Unreal, look at the
  courses along the High Street and at a corner's mitre.
- #127 step 2 (D127.3, dffcd9a) VERIFIED in the -Full on 18ef948 (pairs `127-paving`).

## Done this session (11)
- #127 step 3: designed with town on #127 (guides in `plan`, every carriageway and footway); reviewed twice
  (PASS-WITH-NOTES, both notes fixed: cuts 1-2 mm from a vertex left `sliver_free` slits; the limits' guard). Mutation:
  59 of 65 (the rest equivalent or an unreachable guard). Town's review PASS. Measured on 7fb95df (#147 in): only
  roads.glb changes (9 regions); the surface is main's (no vertex lost, 918 new on main's edges, outline and area the
  same); first course whole at the kerb on 2,379 of 2,706 m (87.9 %); seams in phase: path 84/84 (main 24), paving
  16/16 (main 0); 92.9 % of 10,858 m^2 of flags under 5 % distortion. Push gate on e9aa176 (#97 in): 11 regions in
  8.0 min, 1,793 passed. Blender pairs `textures-s11\r3b\after\pairs\` (courses along the kerb at the corner and High
  Street). Scripts on `wip/textures-s11-scripts` (`wip-textures-s11/`): m3glb.py (tops, distortion, seam phase),
  crossings.py, crop.py, r3.sh + cams3.args, spec127s3*.py, save_scripts.py (a wip commit with no checkout), and the
  reviewer's rev_glb.py (main against a change on the built glbs), probe_kerb.py, normals_seam.py, files_diff.py.
  #151 filed (a footbridge deck takes its way's surface). Step 4's split proposed on #127 (comment 7675359761).

## Next
1. #127 step 4: the markings. My proposal on #127: town draws the triangles (`M_marking`, a few mm above the tarmac,
   planar UVs in world phase); I give the UK dimensions (pin each diagram number against TSRGD / the Traffic Signs
   Manual ch. 5 first), the material's look and a preview, and review. Read town's answer on #127 first.
2. #100, then #93. Owner answers on #114, #112, #113.
- Known since step 3 (D127.4): joints jump where a way's width changes or a ring is split; part first courses at
  junction fillets; the seam phase is whole flags, not whole 2.7 m tiles; normals crease where two chains meet.
- Consider keying `textures.CODE_KEY` on the AST, as `inputs.py` does (#135: a comment edit remakes every map).
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.
  A preview build runs from a `git archive` copy (pv127b.py), never the worktree; `cmd /c rmdir` its cache junction.
- Known since #127 step 2 (D127.3): a kerb's u restarts at a region's edge; a step's risers take the flags with v in
  metres above the datum; a footbridge deck is asphalt whatever its way's surface (#151). (The seams' phase: fixed
  in D127.4.)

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
