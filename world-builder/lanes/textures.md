# Lane: textures

Last updated: 2026-12-14 (session 17)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours and,
since #159, the grass channel), `flags.py` (the flags laid along the street, D127.4), `markings.py` (road markings,
#127 step 4: in streets.py's orbit, town reviews) and `tools/fetch_textures.py`, which surface gets which texture
(walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. The crown prototypes (trees.py from `_radial_normals` down, PROTOTYPES,
`crown_variant`) are this lane's code in town's file (#158): town reviews. Not owned: geometry (buildings, town lanes),
`unreal/` (unreal lane, through the coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras:
`world-builder/cameras/<issue>-<slug>.json`, committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- **#159 on main: 10a17d5 (D159.1).** terrain.glb's `TEXCOORD_1` (u density, v length) for unreal's PCG grass;
  none on any terrain triangle touching what is drawn (`ground.AROUND`; streets, buildings, water, rail, front
  steps, drives, parked cars). Camera `159-grass-channel.json` (before = after): **UNVERIFIED** until a check.
  - Waiting on town: `Streets.drawn_near` (queued as town's push, #159 comment 7691501832); then `build.py`'s bare
    set takes it in place of `paved_near` (1,304 m² of undrawn bands on west-park now bare).
  - Waiting on unreal: option (b) (drop points whose unfiltered first hit is not the ground); once on main and
    checked, relax the triangle rule to the vertex rule, except beside water. Asked it to assert 3 UV channels and
    lightmap index 2 on the terrain.
- **#171 parked on `wip/textures-171b` (535b616, on 10a17d5):** `landuse=recreation_ground` is the town (one tag, a
  test, camera `171-recreation-grounds.json`; D171.1 drafted in the commit message). #171 comment 7692760139.

## Done this session (17)
- #159 rework after rv159 FAIL: the triangle rule (per vertex: the hexagon of six triangles); flights, drives and
  cars in the bare set (terrain exported after `cars.place`, its manifest key kept in place); `origin_bng` in the
  inputs; value pins; built tests (the ray's read 0 on every street, water, rail, step, wall foot and car in all 11
  regions; seams agree but 2 of 6,070 vertices, excused narrowly; a neighbour's step reads u <= 0.1). Mutants
  33/33 + built 9/9 as meant; re-review rv159b PASS-WITH-NOTES, every note fixed. Gate: 11 regions 11.5 min, pytest
  2613 passed, 18 skipped (16.3 min). Pushed 10a17d5; told unreal (#159 comment 7692735443).
- Opened #172 (drives wear the footway's asphalt: block paving or gravel).
- Scripts: `origin/wip/textures-s17-scripts` (`wip-textures-s17/`: `pv159.sh` archive-copy builds, `under.py` ray
  reads, `seamcount.py`, `cams171.py`, `rec171.py`, mutation specs `mut159b.py`, `builtmut.py`).

## Next
1. #171 from `wip/textures-171b`: build west-park, ridgewood, harlands, hempstead, forge-rise in a copy
   (`pv159.sh <sha> 1 <regions>`); measure colour, grass and which untagged paths turn sealed; Blender preview (air
   and eye level); reviewer; town reviews the paths on #171; D171.1 into decisions.md; queue and push.
2. #159 follow-up when town's `drawn_near` lands (one name in build.py's bare set, the seam test unchanged); later
   the vertex rule once unreal's (b) is verified.
3. #100 (ask buildings again on comment 7676762562), #93; town's rv143 notes (grass normal cache key; `kerb_uv`'s
   loop branch). #172 drives' surface.
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.

## Known, not fixed
- #159: a front step or car one region draws across a seam reads u <= 0.084 on the neighbour's ground (3 places);
  hedges' ground keeps its grass (cards hidden in the hedge); 2 seam vertices differ by a one-sided step.
- #106: on a shared gable each slope's eaves end in a part course. #125: a corrupt cache entry is read until deleted
  (deleting `build/textures` is always safe); #135: a remade entry can differ by a level.
- Ground: the outer ring's grass is 4x larger; the surround has no woods or fields of its own; after a ground change
  run `python -m vuckfield surround` (`build changed` does not; the Unreal check does). #107/#114: litter reads orange.
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches; #100 parked on `wip/textures-100` (1fdb79a).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings.
- #127: joints jump where a way's width changes; part first courses at fillets; #163 marking follow-ups.
- WIP branches merged and kept until #118 (the owner's call on old branches): `wip/textures-156`, `-159`, `-159b`,
  `-159c`, `-171` (superseded by `-171b`).

## Blocked / waiting on user
- #114 the woods' floor (three options); #112 slate ridges grey or red; #113 tile-hanging's painted shadow.
