# Lane: textures

Last updated: 2026-12-13 (session 13)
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
- **#158 step 1 (photo leaf cards): parked on `origin/wip/textures-158` (c5496d3), not pushed.** It holds:
  - LeafSet024 (beech) and LeafSet019 (cypress), pinned with `photos.cutouts`;
  - the cards `leaves_s/m/l` and `needles` laid at true leaf size and stored as PNG with alpha;
  - 8 prototypes by kind, radius band and squat or tall (`crown_variant(conifer, radius, height)`; detect's line is
    town's to review, #158 7679336954);
  - `Ground.cover_at` for town; ONE_TILE axes; `CONIFER_REACH` 1.06;
  - camera file `158-leaf-cards.json`; the D158.1 draft in the s13 scratch `d158.md` (copy it below).
  Review rv158 FAILed; b24e844 fixes it, and a re-review was running at hand-off (the coordinator relays it).
  Mutation checks: 25/29 on the first spec (the survivors since tested), 12/12 on the fixes.
- **Why parked:** the Blender preview (#158 comment 7680410376). Conifers better; broadleaves worse: each card reads as
  one flat dense plate (true-size leaves are sub-pixel past a few metres; about 45 % cover filling a round outline).
  Leaves 2x sparser and 5 limbs helped the edges only.

## Done this session (13)
- #158: the sets found and pinned (sources.md rows); the band analysis (radius 1.7-7.0 m; h/r groups); the
  prototypes and cards above; the Blender preview (5 cameras, pairs in the s13 scratch `render\after\pairs\`).
- #159: answered that `TEXCOORD_1` is free (comment 7678821163). #156: agreed with town that I write the water's UVs
  in world phase (comment 7678834027).
- Lessons: a set tested only in scratch; an opacity change moves geometric constants; one-purpose test scenes.

## Next
1. #158 step 1, the broadleaf cards (geometry, bands and detect's line should not change):
   - make each spray's texture irregular, with gaps: separate twig clusters and a ragged outline, not a filled circle;
   - then more and smaller cards per crown, if still needed;
   - re-preview in a GPU slot (`prev158.py` + render_glb, about 1 min; befores in `render\before`).
   Then the push turn: `pushq join textures "#158 ...; fetches LeafSet024/019 into the shared cache (every worktree's
   regions go stale)"`, `wait`; rebase; `tools/fetch_textures.py`, outside any Unreal run; `build changed --jobs 3`;
   `cp build/regions/nursery-lane/manifest.json pipeline/tests/fixtures/nursery-lane.manifest.json`; append D158.1
   (`decisions.py next 158` first, then `index`); full pytest, check, `turn`, push, `done`; tell town and unreal on #158.
2. #156: the water normal map (generated in textures.py, `M_water` gains `T_water_N`); water.py's `uv_m` line in
   world phase (u = E - E0, v = N0 - N from world.json's origin); tests with region origins off the tile grid;
   `untextured` stays until unreal changes verify.py.
3. #159: `TEXCOORD_1` on terrain.glb (u density, v length) from ground.py's cover. Then #100 (ask buildings again on
   comment 7676762562), #93; town's rv143 notes (grass normal cache key; `kerb_uv`'s loop branch).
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
