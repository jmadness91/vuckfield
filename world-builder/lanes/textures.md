# Lane: textures

Last updated: 2026-12-13 (session 12)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours),
`flags.py` (the flags laid along the street, D127.4), `markings.py` (road markings, #127 step 4: in streets.py's orbit,
town reviews) and `tools/fetch_textures.py`, which surface gets which texture
(walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the
coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`,
committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- **#127 step 4, the road markings: on `origin/wip/textures-127d` (4457fac, on main d7aadbb), not pushed.** Town asked
  me to draw them (#127, 16:38): `markings.py`, called from `streets.street_meshes`, one `M_marking` mesh in roads.glb.
  Centre lines (TSRGD 1008: 2 m / 4 m, 100 mm) on two-way main roads 5.5 m+ at 40 mph or less, anchored where a chain
  crosses the region's outline (whole 2 m dashes centred on whole 6 m periods: a seam's dash half each); give-way lines
  (1003A) where a public road ends on one, approach half or full width; a chain ending on another carriageway stops
  short (`_stops`). Conformed to the terrain triangles, 5 mm over the tarmac and landmark roads. `Streets.ways` added
  to `plan`. Reviewer: FAIL on tests only (the drawn result passed every measure: seams 12/12, lift 5.00 mm, nothing
  else moved, 362.6 m^2 in 9 regions), fixed in b30b4d4; its specs' survivors then got tests in e798902 and 4457fac
  (42 tests; spec_rv2 30/36; R8/R9/G4/G5/S4/L4 argued equivalent on #127, comment 7678020103); re-review asked.
  Blender preview of the 6 cameras done (`previews\127s4\after`, as meant; #127 comment 7677936929). D127.5 drafted:
  `textures-s12\d127_5.md`.
  Town's review asked on #127. Camera file `127-markings.json` (6 views, checked). Follow-ups: #163.
- #127 step 3 (D127.4) QUICK-VERIFIED on 31b95c1 (pairs `127-flags-31b95c1`, all as meant).
- **#100 parked** on `origin/wip/textures-100` (1fdb79a), reviewed PASS-WITH-NOTES; what is left, and a question to
  buildings (two town-centre houses now share a gable), on #100 (comment 7676762562).

## Done this session (12)
- #127 step 4: dimensions pinned against TSRGD 2016 / TSM ch. 3, 5 (#127, 16:33; sources.md row); `markings.py` +
  `tests/test_markings.py` (78 tests; the reviewer's spec_rv2 30/36, my spec127s4 27/27, spec127reach 5/5); give-way
  reach made exact (the old +1 m fell short at 17.5-18 deg; nothing drawn changed, 9 regions equal); reviewer
  PASS-WITH-NOTES at 4457fac; #163 opened (roundabout entries, roads over 40 mph, decks, warning lines, zebras).
- #100: `_creases` judged on the roof 3 cm out every 10 cm, both sides or neither, millimetre segments mitred over,
  step faces where bands meet. On 11 regions' captures: one-sided 13.73 -> 0 m, breaks (at 3 cm) 24.87 -> 0.12 m,
  open edges 75.4 -> 29.5 m, apex notches closed; ~38 m less crease capped (slivers under 3 cm). Parked (above).
- #158's split proposed to town (comment 7676780770): textures the leaf sets and the crown prototypes' cards, town the
  hedges' placement and meshes and each tree's context. Scripts: `wip/textures-s12-scripts` (`wip-textures-s12/`).

## Next
1. #127 step 4: read the re-review and town's review on #127; then queue (`pushq.py join textures "#127 step 4"`),
   rebase, `build changed --jobs 3` (every region), full pytest, D127.5 (`decisions.py next 127` gave D127.5; draft
   facts in the review: 362.6 m^2, 12,958 triangles, 9 regions), a Blender preview of the 6 cameras in a GPU slot
   from the coordinator, push. Switch `conform(..., cdt=True)` once #145 lands (town's ask).
2. The coordinator's M6 order (D22.1): #158 (leaf sets, crown prototypes; town answers the split on #158), #156 (a
   CC0 water normal map in photos.py: ambientCG has no water surface (API search, 18:30), so likely a tileable map
   generated in textures.py; ask unreal on #156 whether it comes in water.glb's material or as its own file), #159 (a
   grass density channel from ground.py's cover). Then #100, #93.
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
