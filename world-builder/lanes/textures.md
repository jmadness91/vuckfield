# Lane: textures

Last updated: 2026-12-11 (session 10)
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
- #127 step 2 (D127.3) on main as dffcd9a, UNVERIFIED in Unreal (the pause's -Full shoots `127-paving.json`, 6 views):
  footway asphalt (ambientCG Asphalt031, worn), 450 mm flags (concrete_pavement_02 at 2.7 m), unsealed path
  (gravel_ground_01) by town's pieces; precast kerbs drawn (`_kerb`) on footways and flags both sides, earth under
  paths; every street skirt's UVs along its rim (`kerb_uv` in town's `_skirt`; a closed rim starts at its gentlest
  turn); footbridge decks footway; `glb.wrap` clamps each ONE_TILE axis (kerb v, ridge caps v, platform edges). The
  three sets are in data/cache/textures. In Unreal, look at the kerb's top line (does Interchange's clamp hold?).
- #106 QUICK-VERIFIED on 73a3168 (pairs `106-courses-73a3168`).

## Done this session (10)
- #127 step 2: built on town's paved_by, previewed (Blender pairs `textures-s10\r127\after\pairs\`), reviewed twice
  (PASS-WITH-NOTES; 44 of 44 mutants killed), town's review PASS; gate on aab1252: 11 regions in 8.9 min, tops by
  material = town's pieces, no skirt triangle of 1,291,810 off its UVs by over 1 mm; roads.glb +33.8 %, buildings.glb
  +4.9 %. Scripts on `wip/textures-s10-scripts` (`wip-textures-s10/`): pv127b.py (a preview build from a `git
  archive`), m127.py / sum127.py (tops and skirts by material), uv127.py (skirt UVs on built glbs), spot127.py,
  cams127.py + r127.sh (renders), fetch_to.py, patches and mutation specs. #106: verification commented.

## Next
1. #127 step 3: lay the flags along the kerb (`paving` pieces' UVs by the street's direction; town's pieces, my UVs
   in `paved_meshes`' tops). It also takes the flags' phase at seams (D127.3, Known). Ask town about the interface
   first, on #127.
2. #127 step 4: the markings (town's triangles on roads.glb; the `marking` material is in textures.py).
3. #100, then #93. Owner answers on #114, #112, #113.
- Consider keying `textures.CODE_KEY` on the AST, as `inputs.py` does (#135: a comment edit remakes every map).
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.
  A preview build runs from a `git archive` copy (pv127b.py), never the worktree; `cmd /c rmdir` its cache junction.
- Known since #127 step 2 (D127.3): the 3 m path and 2.7 m flags out of phase at most seams; a kerb's u restarts at a
  region's edge; a step's risers take the flags with v in metres above the datum; a footbridge deck is asphalt
  whatever its way's surface.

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
