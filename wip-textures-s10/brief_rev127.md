Review before push: textures lane, #127 step 2 (the paving's materials, the kerb and its UVs). Also review it as the
town lane (it edits town's `streets._skirt`, `surface_mesh`, `paved_meshes` and town's tests in test_streets.py) and
note what it does to buildings.glb (the front steps' treads are `paving`, whose tile changes).

Read first: `gh issue view 127 --comments` (the hand-over: town's `Streets.paved_by`, `PAVED_MATERIALS[piece]`,
`SKIRT_MATERIALS[(side, piece)]`; textures' answers), `world-builder/memory/lessons.md` (Textures section), and the
draft decision `C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s10\d127_2.md` (it will be D127.3: town's part is D127.2; its "Measured" line is to be filled).

Code: worktree `c:\source\vuckfield-textures`, branch `wip/textures-127c`. Diff to review: `git diff 73a3168 HEAD` (73a3168 is main now)
(town's `paved_by` landed as cb9505d, D127.2; my commits on it: 56fa332, c8f5932 the markings' material for step 4,
not drawn yet, 8c83aab, 09c3c64 sources.md, a65011c two comments). Town's #142 (thin strips of one piece along
another) lands before my push; I rebase onto it then and will tell you if anything of mine moves.
- photos.py: three pinned sets (ambientCG Asphalt031, Poly Haven concrete_pavement_02, gravel_ground_01) and Kinds.
- textures.py: FOOTWAY/PAVING/PATH tiles, `_kerb` (drawn kerb), `rim_starts`, `kerb_uv`, DRAWN, ONE_TILE kerb "v",
  procedural fallbacks (`_make`), the marking material.
- ground.py: `footway_colours`, WORN (M_footway's wear).
- streets.py: `_skirt` returns kerb_uv (rim_starts OR'd into its split mask); both callers; `_skirt_uv` gone; the
  tables set. meshes.py: footbridge decks `footway`.
- tests: test_textures (new), test_ground, five tests moved off `M_paving` (test_pipeline, test_floors, test_trees,
  test_world, test_streets), and three of town's paved_meshes tests now name a one-material table (ONE, ONE_SKIRT).

Builds:
- Baseline: `c:\source\vuckfield-textures\build\regions\` (main 045b912's code, all 11 regions; before paved_by, which
  town says draws the same but for ~50 m of skirt main had lost).
- After: `C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s10\b127r\regions\{town-centre,nursery-lane,ringles-cross}`, built in-process from a
  `git archive` of a65011c (`C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s10\src127\`, whose data\cache is a JUNCTION to the shared cache: never
  delete or write through it) by `pv127b.py`, the photo sets read from `b127\photo_sets\` (the cache's sets plus the
  three new ones, fetched and pin-checked by tools/fetch_textures.py into `sets127\`), maps in `b127r\textures\`.
  It is building now (log `pv127_build.log`, a line per region; started 03:45, about 15 min). `b127\` is the same
  three regions from the same code before my rebase (roads.glb's code identical; its buildings lack main's #106 and
  #59): usable for roads.glb meanwhile. The gate build comes after review, in my push turn.
- My own measures (read them): `m127.py <build root> <regions>` (tops' plan area and skirts by material, against the
  manifest's paved_m2 by piece: town-centre footway 62,750.5 = 62,726.8 + 23.7 of footbridge decks, flags 7,634.3 =
  7,634.3, path 4,959.4; kerb 13,901.5 m^2 + path skirts 1,416.0 = main's 15,345.5 paving skirts), and `uv127.py`
  (every near-vertical triangle's UVs against its top on the built glbs: 0 off by over 1 mm on tarmac, path and kerb
  skirts in all three regions; the faces that are off are deck ribbons, bridge structure and landmark walls, not
  `_skirt`'s).

What I want checked (adversarially; measure on the drawn glbs, not through my functions):
1. The kerb's UVs on every skirt as drawn (kerb, path, and the carriageway's tarmac and landmark skirts, which also take
   kerb_uv now): u continuous along each chain, equal to the run of the top; restarts only at splits; v = depth under
   the top, clamped at 0.3 m; nothing NaN; compact_uv keeps v un-shifted for the kerb (ONE_TILE). The glb's
   sampler is not clamped (ONE_TILE only steers compact_uv, as for the ridge caps): judge whether the kerb's foot
   filtering onto its top row (v near 0 wraps to the image's deepest row) shows. test_unreal_contract's limits.
2. That each piece is drawn in its material and only there: tops' areas by material against the manifest's paved_m2
   by piece; no M_paving top left in roads.glb outside the flags' piece except bridge structure; footbridge decks
   footway and worn.
3. The readers of `M_paving` (all of them: tests, tools, unreal/Scripts) and whether the moved tests still test what
   they did (tops only; like for like areas).
4. Town's point of view: `_skirt`'s extra split per closed rim (vertex counts, smooth shading unchanged elsewhere);
   the changed tests in test_streets.py still guard what they guarded.
5. CI without the sets (`VUCKFIELD_PHOTOS=0`): procedural footway, path, kerb at the same means.
6. Mutation checks of the new and changed tests with `python world-builder/mutate.py <spec.py>` (every changed line,
   plumbing included: the tables, the import, the two call sites, ROAD_MATERIAL, WORN).

Rules on this PC: your scratch folder `C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\rev-textures-s10-127\` only; never write in any worktree, build/ or
data/cache. An Unreal check (-Quick) may run during your review: while `UnrealEditor` is in `tasklist`, no Blender,
no full pytest, no build with more than one process. Run python with `c:\source\vuckfield-textures\pipeline\.venv\
Scripts\python -I`, tests with `VUCKFIELD_BLENDER=C:\nonexistent\blender.exe`. Verdict: PASS / PASS-WITH-NOTES / FAIL
with numbered notes, each with the measure and where its script and output are.
