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
- **#127 step 4, the road markings (D127.5): on main, UNVERIFIED until the next check shoots `127-markings.json`.**
  `markings.py` (mine, in streets.py's orbit), called from `street_meshes`: one `M_marking` mesh in roads.glb, centre
  lines (1008) and give-way lines (1003A), conformed by CDT (#145), 5 mm over the tarmac. Reviewer PASS-WITH-NOTES
  (4457fac), PASS on the reach fix (98701d9); town PASS (#127, comment 7678211609; its three notes done). Blender
  preview of the 6 cameras as meant (`previews\127s4\after`). Follow-ups: #163.
- #127 step 3 (D127.4) QUICK-VERIFIED on 31b95c1 (pairs `127-flags-31b95c1`, all as meant).
- **#100 parked** on `origin/wip/textures-100` (1fdb79a), reviewed PASS-WITH-NOTES; what is left, and a question to
  buildings (two town-centre houses now share a gable), on #100 (comment 7676762562).

## Done this session (12)
- #127 step 4: dimensions pinned against TSRGD 2016 / TSM ch. 3, 5 (#127, 16:33; sources.md row); `markings.py` +
  `tests/test_markings.py` (78 tests; the reviewer's spec_rv2 30/36, my spec127s4 27/27, spec127reach 5/5); give-way
  reach made exact (the old +1 m fell short at 17.5-18 deg; nothing drawn changed, 9 regions equal); reviewer
  PASS-WITH-NOTES at 4457fac; #163 opened (roundabout entries, roads over 40 mph, decks, warning lines, zebras).
  Pushed after town's PASS and #145: CDT conform, D127.5; built 362.6 m^2 / 12,996 triangles in 9 regions, nothing
  else moved, seams 12/12; gate 1,928 passed (15.8 min), build changed 9.9 min.
- #100: `_creases` judged on the roof 3 cm out every 10 cm, both sides or neither, millimetre segments mitred over,
  step faces where bands meet. On 11 regions' captures: one-sided 13.73 -> 0 m, breaks (at 3 cm) 24.87 -> 0.12 m,
  open edges 75.4 -> 29.5 m, apex notches closed; ~38 m less crease capped (slivers under 3 cm). Parked (above).
- #158's split proposed to town (comment 7676780770): textures the leaf sets and the crown prototypes' cards, town the
  hedges' placement and meshes and each tree's context. Scripts: `wip/textures-s12-scripts` (`wip-textures-s12/`).

## Next
1. #127 step 4: read the -Quick's pairs `127-markings-<sha>` (how 5 mm of paint reads, on the red High Street too).
2. The coordinator's M6 order (D22.1):
   - #158, split agreed (comment 7678188188): the crown prototypes are mine, kept within today's unit envelope; the
     tree context is a trees.json field of town's, built on my land-cover function; hedges go in town's hedges.glb.
     ambientCG LeafSet024 is an atlas (2K-JPG 15.2 MB), fits `photos._ambientcg`; cut it into cards.
   - #156: a water normal map. ambientCG has no water surface (API, 18:30), so likely one generated in textures.py.
     Asked unreal on #156 (comment 7678036125): in water.glb's material (UVs) or its own file (world position).
   - #159: a grass density channel from ground.py's cover.
   Then #100 (wip/textures-100, 1fdb79a; buildings' answer on #100), #93.
- From town's rv143 (not yet looked at): my worktree's cached `grass-325c051f96dcd6d0.normal.jpg` differs from
  town's under the same key; `textures.kerb_uv`'s loop branch is no longer reachable from streets.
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
