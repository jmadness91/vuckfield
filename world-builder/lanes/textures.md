# Lane: textures

Last updated: 2026-12-15 (session 19)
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
- **#159 D159.2 and #172 D172.1: reviewed, gate-built, NOT pushed** (session 19 handed off for context before the
  full pytest, which could not run before the 15:35 -Quick). Branch `wip/textures-159-172-push` on origin: two
  commits on main 4250feb, a3f0bd5 (#159, D159.2 with its decisions entry and index line) and 5fd5768 (#172, D172.1,
  its decision, `sources.md` row and camera `172-drive-pavers.json`). Ready to push as they stand:
  - Both reviews passed with notes, all applied (rv159d: D159.2's wording; rv172: the drive in test_ground's synthetic
    photo test, its occlusion share in the photo test, cameras off the cars). Mutation: mut172 21 of 21; rv172's
    survivors R7, R10, R13 die in the synthetic test, R9 in the occlusion assert.
  - The set `ambientcg-PavingStones118` is in the shared cache (fetched 15:07), pinned in `photos.SETS`.
  - Gate build of all 11 in the worktree from 5fd5768: 15:08-15:25, 16.7 min, 11 of 11 ok; nursery-lane's manifest
    reads `textures.drive` `ambientcg:PavingStones118`, its M_drive `T_drive_N` and `T_drive_ORM`. Not yet run: the
    full pytest (it would have run into the 15:35 -Quick). The turn was released at 15:15 to town's #177
    (next in the queue); once #177 lands the base moves: rebase, then `build changed` shows what to rebuild.
- **To push (session 20):** `git checkout -B push-159-172 origin/wip/textures-159-172-push`; `pushq.py join
  textures`, `wait`; if main moved, rebase (decisions.md and the index merge by union) and `build changed --jobs 3`;
  check.py; the full pytest (compare its skips with 18); nursery-lane's manifest `textures.drive` must read
  `ambientcg:PavingStones118` and its roads.glb's M_drive carry `T_drive_N` and `T_drive_ORM`; `cameras.py check` on
  `172-drive-pavers.json`; `turn` at each step; push; `done`. D159.2 must land before unreal's D159.3 (check.py wants
  #159's decisions 1, 2, 3). Then tell #159 and #172 they are on main.
- #171 (e31c700): UNVERIFIED until a check carries it.

## Done this session (19)
- D159.2 measured on all 11 against main (1,007 vertices regain grass; only terrain.glb's TEXCOORD_1 changes) and
  re-reviewed (rv159d). #172 chosen (Blender pairs and two re-tints), coded, tested, reviewed (rv172).
- #177: agreed with town that its push carries the car park's dress (the tarmac's set and wear, comment 7737956755);
  bay lines will be an issue for me (markings) once #177 lands. #172: town's `M_drive_edge` offer declined, and
  `streets.py:47`'s stale comment left to town (comment 7739497704). #159: comment 7739501873.
- Scripts: `origin/wip/textures-s19-scripts` (`wip-textures-s19/`): `mkcopy.py` (an archive copy whose cache holds a
  set not yet fetched; it should also copy world-builder/, unreal/ and the .gitignore files), `pvbuild.sh`,
  `retint.py` + `rendervar.sh` (re-tint one image in a built glb and render it, ~30 s a look), `render172.sh`,
  `cmp172.py`, `mut172.py`, `getset.py`, the drafts `d159_2.md`, `d172_1.md`, the reviewer briefs.

## Next
1. Push D159.2 and #172 (above).
2. **#179:** copses in parks are drawn as lawn (Boothland Wood's north end, 201 vertices), and woodland path
   604706590 is sealed. If it slips, tell town on #179 (town can make `paved_by` read the canopy).
3. **#159's vertex rule** once unreal's D159.3 is on main and checked.
4. #177's bay lines (markings), once town opens the issue; #100 (buildings' answer; default (b), keep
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
  `-159-172`, `-171`.., `-172`; `-171-159` (the old lane branch).

## Blocked / waiting on user
- #114 the woods' floor (three options); #112 slate ridges grey or red; #113 tile-hanging's painted shadow.
