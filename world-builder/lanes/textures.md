# Lane: textures

Last updated: 2026-12-14 (session 15)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours),
`flags.py` (the flags laid along the street, D127.4), `markings.py` (road markings, #127 step 4: in streets.py's orbit,
town reviews) and `tools/fetch_textures.py`, which surface gets which texture
(walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. The crown prototypes (trees.py from `_radial_normals` down, PROTOTYPES,
`crown_variant`) are this lane's code in town's file (#158): town reviews. Not owned: geometry (buildings, town lanes),
`unreal/` (unreal lane, through the coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras:
`world-builder/cameras/<issue>-<slug>.json`, committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- **#158 step 1 is on main: 302ce38 (D158.1), 2026-12-14 03:25.** Photographed leaf cards (LeafSet024/019, fetched into
  the shared cache) on 8 crown prototypes; broadleaf cards are clumps of sprays (`CLUMP_CLEAR` (-0.6, 0.2),
  `CLUMP_TRIES` 1000); colours pinned (`LEAVES_MEAN`, `NEEDLES_MEAN`, `NEEDLE_COLOUR`). Reviews rv158 FAIL, aec5049 and
  rv158c PASS-WITH-NOTES, all notes fixed. **UNVERIFIED** in Unreal: the -Quick that shoots `158-leaf-cards.json` (5
  cameras) goes after buildings' #157 lands (coordinator); read its pairs. Preview (Blender, main | s13 | s15): s15
  scratch `render\three\`. #158 comments 7685535096, 7686515079. Session 15 handed off at the coordinator's call.
- Tools and the #156 drafts: `origin/wip/textures-s15-scripts`, folder `wip-textures-s15/` (also in s15 scratch):
  `i156-draft.py`, `water_n.py`; `crownview.py` (`VARIANT` env overrides), `fill.py` (opaque share inside each crown's
  outline), `prev.sh` + `prev158.py` (preview build, render_glb of the 5 cameras), `m9.py` (cost over every tree).
  s14's on `wip/textures-158-scripts`. The 158 wip branches are deleted (squashed into 302ce38).

## Done this session (15)
- #158: note 1 (colour targets pinned and named in the test; M1, M2 killed), push conditions, the clumps redone by
  measure (`fill.py`: v3 0.74-0.80 of the outline, main 0.83-0.94, B 0.82-0.90; 100 cards: no denser, +31 % tris),
  Blender preview, review rv158c (fake beech leaves at real proportions), gate (11 regions 9.8 min; pytest 2142 passed,
  16.7 min), push. Took D158.1; town's hedges take D158.2+.

## Next
1. #156: `T_water_N`, a ripple normal map 4 m a tile (`WATER_TILE_M`, = M_Water's `TileM`; write
   `files.water.flow.normal_tile_m` in the manifest and tell unreal on #156). Drafts: `wip-textures-s15/i156-draft.py`
   and `water_n.py` (FFT ripples 0.08-1 m, slopes rms 0.1, exactly periodic; trimesh's PNG about 240 KB). `NORMAL_ONLY`
   (water keeps `meshes.COLOURS`; `_material` gives it `normalTexture`); water.py's `uv_m` in world phase (u = E - E0,
   v = N0 - N from world.json's origin); tests with region origins off the 4 m grid; `untextured` stays.
2. #159: `TEXCOORD_1` on terrain.glb (u density, v length) from ground.py's cover. Then #100 (ask buildings again on
   comment 7676762562), #93; town's rv143 notes (grass normal cache key; `kerb_uv`'s loop branch).
- Review town's `M_hedge` stand-in when town asks on #158 (it rebases onto 302ce38's textures.py).
- #127 step 4: read the -Quick's `127-markings-<sha>` pairs (5 mm paint, the red High Street) when they land.
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.

## Known, not fixed
- #106: on a shared gable each slope's eaves end in a part course. #125: a corrupt cache entry is read until deleted
  (deleting `build/textures` is always safe); #135: a remade entry can differ by a level.
- Ground: the outer ring's grass is 4x larger; the surround has no woods or fields of its own; after a ground change
  run `python -m vuckfield surround` (`build changed` does not). #107/#114: sunlit litter reads orange.
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches; #100 parked on `wip/textures-100` (1fdb79a).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings.
- #127: joints jump where a way's width changes; part first courses at fillets; #163 marking follow-ups.

## Blocked / waiting on user
- #114 the woods' floor (three options); #112 slate ridges grey or red; #113 tile-hanging's painted shadow.
