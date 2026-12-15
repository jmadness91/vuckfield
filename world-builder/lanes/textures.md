# Lane: textures

Last updated: 2026-12-15 (session 20)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours and,
since #159, the grass channel), `flags.py` (the flags laid along the street, D127.4), `markings.py` (road markings,
#127 step 4: in streets.py's orbit, town reviews) and `tools/fetch_textures.py`, which surface gets which texture
(walls by building kind, roofs' coverings, ground, roads, paving, drives), the PBR maps in the glb materials
(`glb.name_images`) and UVs (scale, and `textures.compact_uv` in `build._export`; shared with care: meshes.py, glb.py,
build.py, surround.py, roofs._wall_bands, roofs._roof_uv, roofs._course_origin). Roof caps (`roofs.ridge_caps`,
`_creases`, `_caps`) are this lane's code on buildings' roofs: buildings reviews changes to them. The crown prototypes
(trees.py from `_radial_normals` down, PROTOTYPES, `crown_variant`) are this lane's code in town's file (#158): town
reviews. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the coordinator). Queue:
`gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`, committed with the
change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- **#159 D159.2 (1baeba7) and #172 D172.1 (bfde685) on main**, pushed in one turn on town's #177 (3f618d2):
  UNVERIFIED until a check carries them (camera `172-drive-pavers.json`; D159.2 changes only terrain.glb's
  TEXCOORD_1). Unreal's D159.3 may follow now. #171 (e31c700): QUICK-VERIFIED on 3d87dc9, with one CHECK (Next 1).
- Nothing in flight: no WIP of this session but its scripts.

## Done this session (20)
- Pushed D159.2 and #172 after town's #177. Rebase conflicts, predicted from `wip/town-177`'s own diff while waiting:
  build.py's bare set (`_grass_bare(..., [..., parks, ...])`) and textures.py's FLAT, SPECS, `_make` (the drive's
  and the car park's lines side by side). Gate on 3f618d2: `build changed --jobs 3` 11 of 11 in 14.4 min, full pytest
  2733 passed, 33 skipped (#177's gate 32; this lane runs one more skip than town's), check.py, all 11 manifests'
  `textures.drive` `ambientcg:PavingStones118`, nursery-lane's M_drive `T_drive_N` and `T_drive_ORM`.
  `drives-up-the-lane` re-aimed 1-2 m east at the gate (a car parked since #177 blocked it at 45 m); all four shots
  "as given". Told #159 (7742487730) and #172 (7742488230).
- -Quick on 3d87dc9 (f217e5a) PASS; one CHECK on #171's `05_rec-victoria-wood`: the floor in frame still reads
  litter (diff 0.26 %). Posted on #179 (7741234809).
- Scripts: `origin/wip/textures-s20-scripts` (`wip-textures-s20/`): `cleanup19.py` (deletes archive copies, junctions
  unlinked first), `gatecheck.py` (manifests' drive set, M_drive's maps), `camtry.py` (re-aims of one shot through
  `cameras.py check`). Session 19's copies deleted.

## Next
1. **#179, with the 171/05 CHECK first:** sample the built terrain along `rec-victoria-wood`'s line (from
   547160,120255 to 547128,120214: grass channel, litter share) and re-aim the shot onto Boothland Wood's 201 lawn
   vertices or correct its note; then #179 itself (a copse in a park keeps its woodland floor; path 604706590
   unsealed under the trees). If it slips, tell town on #179 (town can make `paved_by` read the canopy).
2. **#177's dress review**, town's ask (comment 7741412940): read the car park's lines in 3f618d2 (`SPECS`, `FLAT`,
   `photos.KINDS["car_park"]`, `ground.WORN`), against my answer on #177 (7737956755's thread).
3. **#186** (town's issue): bay lines from `cars.bays`' layout (markings.py).
4. #159's vertex rule once unreal's D159.3 is on main and checked; #100 (buildings' answer; default (b), keep
   `crease_length`); #93; town's rv143 notes (the grass normal cache key; `kerb_uv`'s loop branch).
- Scratch files go in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets go there too, never in
  data/cache.

## Known, not fixed
- #179: Boothland Wood's north end, inside Victoria Pleasure Ground, has lawn for litter at 201 vertices; its path
  604706590 is sealed under the trees (D171.1).
- #159: bare vertices touching nothing drawn: 132 on the world's outer edge, 15 inside (railway ground wider than
  rail.glb, a landmark, an undrawn `building=service`). A front step or car one region draws across a seam reads
  u <= 0.084 on the neighbour's ground (3 places). Call-site mutants of the bare set (steps, cars, houses dropped)
  are guarded only by the built test (rv159d).
- #172: pavers 175 mm long at the set's scale (3:1), about 13 % shorter than a 200 mm UK block: the owner's look.
  One look for every drive (a mix by drive would be town's material choice).
- #106: on a shared gable each slope's eaves end in a part course. #125: a corrupt cache entry is read until deleted
  (deleting `build/textures` is always safe). #135: a remade entry can differ by a level.
- Ground: the outer ring's grass is 4x larger. The surround has no woods or fields of its own. After a ground change,
  run `python -m vuckfield surround` (`build changed` does not; the Unreal check does). #107/#114: litter reads
  orange.
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches. #100 is parked on `wip/textures-100` (1fdb79a).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings.
- #127: joints jump where a way's width changes; part first courses at fillets. #163: marking follow-ups.
- WIP branches kept until #118 (the owner's call): merged or superseded `wip/textures-156`, `-159`..`-159e`,
  `-159-172`, `-159-172-push`, `-171`.., `-172`; `-171-159` (the old lane branch).

## Blocked / waiting on user
- #114 the woods' floor (three options); #112 slate ridges grey or red; #113 tile-hanging's painted shadow.
