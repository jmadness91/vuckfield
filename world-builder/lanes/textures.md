# Lane: textures

Last updated: 2026-12-14 (session 16)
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
- **#156 step 3 (D156.4) is ready on `wip/textures-156` (79f20cf + 862e105), NOT pushed: it waits for unreal.**
  `T_water_N` (512 px over 4 m, ripples 0.1-4/3 m, k^-2.5, slopes rms 0.1, glTF convention) as `M_water`'s
  `normalTexture`; `water.uv_m` east/south of world.json's origin as stored (trimesh writes 1 - v);
  `files.water.flow.normal_tile_m` 4.0. Camera file `156-water-ripples.json` (4 views, passes check).
  - Review rv156s3 FAIL (both fixed in 862e105 except the 2nd): (1) v ran north in the glb; (2) **unreal's
    `_measure_materials` counts M_water (T_water_N, no T_water) as mismatched**: the next check would fail
    "materials imported" in 8 regions. Asked unreal on #156 (comment 7687490896): want `T_x` only where the glb
    material has a base colour map (+ a normal-only case in `test_ue_importer_flow`, the same rule in
    `test_unreal_contract.py:241`). **Push only after that lands on main.** Re-review of 862e105: **PASS-WITH-NOTES**
    (7/7 mutants killed; its one note, a lesson's wording, fixed); its push condition: the gate's
    `test_built_water_ripples_in_the_worlds_phase` passes in all 8 water regions (only town-centre was built).
  - #156 comments: 7686922843 (the map, for unreal and town), 7687490896 (the ask). Unreal's `TileM` from the
    manifest is on `wip/unreal-hedges-tilem` (4bd2018); then the AST/fake-unreal tie test may go.
- **#158 step 1 on main: 302ce38 (D158.1).** UNVERIFIED until the -Quick that shoots `158-leaf-cards.json`.
- Tools: `origin/wip/textures-s16-scripts` (`wip-textures-s16/`: ripples.py, prev156.py + variants.sh (re-texture a
  built water.glb, render, ~15 s), pv156.sh (preview build from an archive), pvtest.sh, measure_*.py, mut_*.py);
  s15's on `wip/textures-s15-scripts`. Previews: s16 scratch `r\built\pairs\` (the built water), `r\strip-bridge.jpg`.

## Done this session (16)
- #156 step 3: look first (4 spectra in Blender, ~15 s each by re-texturing a built glb), code, tests (convention by
  the slopes' curl, band ends over the 8-bit noise, power law; UVs in the exported glb), mutants 16/17 + 11/11 + 6/6
  (A15 equivalent), gate build of 79f20cf (14.7 min, now stale), review FAIL, fixes, one-region rebuild (built test
  passes), re-review. Two lessons (test what the file stores; a new material shape is a case for every lane's checks).

## Next
1. #156 step 3: on unreal's `_measure_materials` fix (and a re-review PASS): queue, rebase, `build changed` (every
   region: town's #158 adds a cache file), full pytest, check, push; tell unreal and town on #156.
2. #159: `TEXCOORD_1` on terrain.glb (u density, v length) from ground.py's cover (design: #159 comment by textures
   s13; trimesh writes one UV set, so the second likely goes in through glb.py). Then #100 (ask buildings again on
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
