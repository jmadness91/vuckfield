# Lane: textures

Last updated: 2026-12-11 (session 10)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours) and
`tools/fetch_textures.py`, which surface gets which texture (walls by building kind, roofs' coverings, ground, roads,
paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv,
roofs._course_origin). Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs:
buildings reviews changes to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the
coordinator). Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`,
committed with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- #127 step 2's materials are reviewed and ready on `wip/textures-127c` (aabd83d, rebased on main 4b6a85e), NOT on
  main: they wait for town's #142 (thin strips of one piece along another: hairlines once the pieces differ), then go
  through the queue. Review PASS-WITH-NOTES twice; every note fixed or recorded in D127.3 (drafted on the branch).
  - Town's tables set (footway, paving, path tops; kerb, kerb, path skirts both sides); `kerb_uv` in town's `_skirt` at
    both call sites (`_skirt_uv` gone); a closed rim starts at its gentlest turn (no shading break: 0.00 deg at every
    start, against up to 38.5 deg first-by-x); footbridge decks `footway`; `glb.wrap` clamps every ONE_TILE axis (the
    kerb's v, the ridge caps' v, the platform's edges: each measured within one tile); the five `M_paving` readers read
    every piece's top; town's one-material tests name their table; values named in tests (44 of 44 mutants killed over
    two rounds). Camera file `world-builder/cameras/127-paving.json` (6 views, checked).
  - The three sets are fetched and pin-checked in the scratchpad (`textures-s10\sets127\`, by tools/fetch_textures.py
    through `fetch_to.py`): copy them into data/cache/textures INSIDE the push turn, or run `python -I
    tools/fetch_textures.py` there (it fetches only the missing sets).
  - Preview: Blender pairs of the 6 cameras, main (045b912's build) against a build of the change (3 regions):
    `textures-s10\r127\after\pairs\`. The flags, the footways' asphalt and kerb edging and the path read as meant. The
    red roads there are M_landmark (the High Street and Nursery Lane are landmark roads), the same before and after.
- #106 QUICK-VERIFIED on 73a3168 (pairs `106-courses-73a3168`).

## Done this session (10)
- #127 step 2 built on town's cb9505d (D127.2), previewed, reviewed twice (notes 1, 2, 4, 8 fixed; 3, 5, 7 recorded
  in D127.3; 6 carried by the unreal lane, 48b4f57). D127.3 drafted. Scripts on `wip/textures-s10-scripts`
  (`wip-textures-s10/`): pv127b.py (a preview build from a `git archive` copy), m127.py (tops and skirts by material
  against the manifest's paved_m2), uv127.py (every skirt's UVs against its top on built glbs), spot127.py, cams127.py
  + r127.sh (renders), fetch_to.py, the patches and mutation specs. #106: verification commented.

## Next
1. #127 step 2 push, when the coordinator relays that #142 is on main:
   - `git checkout wip/textures-127c && git rebase origin/main` (conflicts possible in test_streets.py if #142 edits
     town's paved_meshes tests; mine add ONE / ONE_SKIRT).
   - `pushq.py join textures "#127 step 2: the paving's materials; three sets into data/cache/textures (every
     worktree rebuilds)"`, `wait`; in the turn: put the three sets in data/cache/textures; `build changed --jobs 3`
     (all 11 regions); `uv127.py` and `m127.py` on all 11 (build root `build`), file sizes of roads.glb and
     buildings.glb against main's; fill D127.3's "Measured:" line (decisions.md, the last entry); full pytest; check.py;
     `cameras.py check`; turn; push `HEAD:main` with `wip-textures-s10/commit127.txt` as the message (add the
     Measured numbers); done. Then reset `lane/textures` to main.
   - If #142 changes the pieces, re-run m127 on the gate build; nothing of mine should need to change.
2. #127 step 3 (the flags laid along the kerb: `paving` pieces' UVs by the street's direction; also fixes the flags'
   phase at seams, D127.3 Known), then step 4 (markings: town's triangles; the material is on the branch).
3. #100, #93. Owner answers on #114, #112, #113.
- Consider keying `textures.CODE_KEY` on the AST, as `inputs.py` does (#135: a comment edit remakes every map).
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.
  Scripts of sessions 9 and 10 on branches `wip/textures-s9-scripts`, `wip/textures-s10-scripts`. A preview build
  runs from a `git archive` copy (pv127b.py), never the worktree; its `data\cache` is a junction: `cmd /c rmdir` it
  before deleting the copy (`textures-s10\src127\`).
- Once #127 step 2 is on main (Known, D127.3): the 3 m path and 2.7 m flags are out of phase at most seams and a
  kerb's u restarts at a region's edge; a step's risers take the flags with v in metres above the datum.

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
