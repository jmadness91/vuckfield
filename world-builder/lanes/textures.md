# Lane: textures

Last updated: 2026-12-15 (session 18)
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
- **#171 on main: e31c700 (D171.1).** `landuse=recreation_ground` is the town's mown lawn, as `leisure=` was: nine
  playing fields (22 ha). Camera `171-recreation-grounds.json` (8 views): **UNVERIFIED** (main is checked up to
  7f5a5d2). Issue open until the check.
- **#159 follow-up (D159.2) on `wip/textures-159d` (a5c67ed, on e31c700):** `build._grass_bare` takes town's
  `Streets.drawn_near` in place of `paved_near`, so grass grows on bands the ground is only shaped for. rv159c's
  notes are applied (the test sees the box cut, the car is off the road; mut159c 7 of 7 killed). Left to do:
  - D159.2's 11-region numbers on this base;
  - the re-review;
  - queue and push.

## Done this session (18)
- **#171 pushed (e31c700).** Measured in a copy (11 regions against main): the grounds' albedo moves to the lawn's,
  grass v 0.33-0.82 -> 0.14-0.16, 1,249 m² of untagged paths `M_path` -> `M_footway` with 307 m² of `M_kerb` sides,
  55 trees take garden as context; nursery-lane and budletts byte-identical. Blender preview from the air and at eye
  level. rv171 PASS-WITH-NOTES, all fixed (Boothland Wood's copse and path 604706590: #179 opened; mut171 6 of 6).
  Town reviewed the paths (comment 7735148518). Gate: 11 regions 11.9 min; pytest 2671 passed, 18 skipped (20.3 min).
- **#159 (D159.2):** measured on the copy against #171's build: 1,007 vertices (4,028 m²) regain grass in six
  regions (budletts 368, west-park 312, harlands 206, hempstead 85, ridgewood 35, town-centre 1); none lose any;
  only terrain.glb changes. rv159c PASS-WITH-NOTES; its notes are in a5c67ed. D159.2 is claimed on #159; unreal took
  D159.3 (option b).
- **#172 / #174:** split agreed with town: #174 draws the drive's shape, #172 what it wears. #174 landed as ceb0809
  (D174.1): the drive's skirt is now `M_kerb` edging, and herringbone on planar world UVs is fine. Candidate sets
  (ambientCG, CC0): PavingStones118 (red herringbone, 175 cm), 110 (grey blocks), 137 (buff).
- #100: asked buildings again (comment 7735128267); no answer yet.
- Scripts: `origin/wip/textures-s18-scripts` (`wip-textures-s18/`): `pvpar.sh` (archive-copy builds, cache
  junctioned), `measure171.py`/`paths171.py`/`way171.py`, `measure159c.py`, `mut171.py`/`mut159c.py`,
  `render171.sh`, `acgsurvey.py`/`getcand.py`/`sheet.py` (#172), `d159_2.md` (D159.2's draft, MEASURE11 to fill).

## Next
1. **#159 D159.2** from `wip/textures-159d`:
   - rebase it;
   - build all 11 regions in a copy (`pvpar.sh`), compare with main's build using `measure159c.py`, and fill in
     `d159_2.md` (the 11 regions, the seam facts, the leftovers: 15 inside boxes, 132 at the world's edge);
   - send it to the reviewer, then queue and push. It needs no camera.
   - Later, the vertex rule, once unreal's D159.3 is on main and checked.
2. **#172 the drives' surface** on main (ceb0809):
   - choose a set and pin it in `photos.SETS`, with a procedural fallback;
   - `textures.SPECS["drive"]` (tile, roughness) and `fetch_textures`;
   - a `sources.md` row, a camera, the seam test, a Blender preview and the reviewer.
3. **#179:** copses in parks are drawn as lawn, and the woodland path is sealed. If it slips, tell town on #179. Then
   #100 (buildings' answer; the default is (b), keep `crease_length`), #93, and town's rv143 notes (the grass normal
   cache key; `kerb_uv`'s loop branch).
- Scratch files go in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets go there too, never in
  data/cache.

## Known, not fixed
- #179: Boothland Wood's north end, inside Victoria Pleasure Ground, has lawn for litter at 201 vertices; its path
  604706590 is sealed under the trees (D171.1).
- #159: undrawn pavement bands stay bare until D159.2. A front step or car one region draws across a seam reads
  u <= 0.084 on the neighbour's ground (3 places). Hedges' ground keeps its grass. 2 seam vertices differ by a
  one-sided step.
- #106: on a shared gable each slope's eaves end in a part course. #125: a corrupt cache entry is read until deleted
  (deleting `build/textures` is always safe). #135: a remade entry can differ by a level.
- Ground: the outer ring's grass is 4x larger. The surround has no woods or fields of its own. After a ground change,
  run `python -m vuckfield surround` (`build changed` does not; the Unreal check does). #107/#114: litter reads
  orange.
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches. #100 is parked on `wip/textures-100` (1fdb79a).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings.
- #127: joints jump where a way's width changes; part first courses at fillets. #163: marking follow-ups.
- WIP branches kept until #118 (the owner's call): merged `wip/textures-156`, `-159`, `-159b`, `-159c`, `-171`,
  `-171b`, `-171c`, `-171-push`; `-171-159` (the old lane branch; its #159 work is now in `-159d`).

## Blocked / waiting on user
- #114 the woods' floor (three options); #112 slate ridges grey or red; #113 tile-hanging's painted shadow.
