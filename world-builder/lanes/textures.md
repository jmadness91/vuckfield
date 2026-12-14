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
- **#156 step 3 on main: 31f65af (D156.4), `T_water_N`.** UNVERIFIED until a check shoots `156-water-ripples.json`
  (4 views, town-centre's Uck); M_Water's Strength 0.6 to rejudge on it (unreal). #156 comment 7689329808.
- **#159 (D159.1, drafted) on `wip/textures-159` (8f0e836, based before 31f65af): review rv159 FAIL**, to rework:
  1. **The ray reads u interpolated over the 2.83 m triangle**, so the vertex rule (0 within `BARE_M` 1 m) leaves
     u > 0 on 30.6 % of west-park's paths. Plan (a): zero every corner of each terrain triangle that touches drawn
     ground (`Ground.grass(e, n, faces, drawn)`; costs 10-14 % of open ground's grass); asked unreal on #159
     (7689330136) whether it would rather drop points whose unfiltered first hit is not the ground (b).
  2. Front-step flights into the bare set: main's c1f122e gives `flight.footprint()`; the terrain export must then
     follow `building_meshes` (keep `files` order: reserve the `terrain` key first). 3. Parked cars (#157) on full
     grass: their footprints too. 4. Pin GRASS/PASTURE as literals in the tests (R3, R4 survived). 5. D159.1 text
     (seams: rv159 found 4 seams identical incl. town-centre|hempstead; fresh imports, never reimports).
  - Also in that push (town's #156 note): `origin_bng` into `inputs.py`'s fingerprint, a `CHANGES` row in test_inputs.
  - Tools: `look159.py` (grass maps from above), `measure159.py`, `seam159.py`, `cmp159.py`, `builtmut159.py`
    (breaks a built copy), `mut_g.py` (14/14) in s16 scratch; rv159's `under.py`/`fix_sim.py` in scratch `rv159\`.
- #171 (new): `landuse=recreation_ground` (12 ha, West Park's) drawn as countryside: colour, long grass, paths.
- **#158 step 1 on main: 302ce38 (D158.1).** UNVERIFIED until the -Quick that shoots `158-leaf-cards.json`.
- Tools: `origin/wip/textures-s16-scripts` (`wip-textures-s16/`); s15's on `wip/textures-s15-scripts`. The 156 wip
  branch is merged (squashed into 31f65af): delete `wip/textures-156`.

## Done this session (16)
- #156 step 3: look first (4 spectra in Blender, ~15 s each), code, tests, mutants 16/17 + 11/11 + 6/6, review FAIL
  (v north as stored; unreal's map check), fixes, re-review PASS-WITH-NOTES, town's review PASS-WITH-NOTES; gate
  (11 regions 15.5 min, pytest 2410 passed in 17.8 min), pushed 31f65af. #159 drafted, reviewed (FAIL above).
  Lessons: test what the file stores; then what the consumer reads; a new material shape is a case for every lane;
  a WIP review needs every region built; squash locally (a force-push to a wip branch is refused).

## Next
1. #159 rework (above), then rebase onto main (c1f122e's flights, cars.json), build every region in an archive copy
   before review, re-review (unreal's and town's view), queue, push; tell unreal on #159.
2. #171 (town reviews: paths in the town). Then #100 (ask buildings again on comment 7676762562), #93; town's rv143
   notes (grass normal cache key; `kerb_uv`'s loop branch).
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
