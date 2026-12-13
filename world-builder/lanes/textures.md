# Lane: textures

Last updated: 2026-12-13 (session 14)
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
- **#158 step 1: parked at the pause on `origin/wip/textures-158b` (fb4e81d, on 12bdcc5), not pushed to main.** It is
  s13's work (c5496d3, rebased; `wip/textures-158` keeps the pre-rebase copy: a rebased branch cannot go back to its
  name without a force push) plus the broadleaf redo: `textures._spray` now lays clumps of sprays (`CLUMP_R`,
  `CLUMP_CLEAR`, `CLUMP_TRIES`, `CLUMP_SPRAY_M`) thrown over the card's circle, joined to its foot by limbs.
  Conifers, bands, `crown_variant` and detect's line are unchanged. The D158.1 draft is in s13's scratch `d158.md`
  (its "Rejected" and "Consequences" need the clumps and the new leaf area). aec5049's re-review of c73e630:
  PASS-WITH-NOTES, not pushable until note 1 and its push conditions are done; the clumps (57ec9e3, fb4e81d) unreviewed.
- Tools: `origin/wip/textures-158-scripts`, folder `wip-textures-s14/`: `crownview.py` (a CPU ray-caster of single
  crowns: trilinear mips, alpha cut at 0.5, sun shadows; no GPU slot), `sheet.py` (each card and its mips cut at 0.5,
  measured), `opacity.py`, `cvall.sh` + `compose.py`. They read the leaf sets from s13's scratch `sets\`: re-point.

## Done this session (14)
- #158 look-first, no Blender. The mip sheet at 64-128 px (a card 80-300 px on screen, 10-40 m) explains s13's plates:
  each card is 1 connected piece with 0-4 holes at 64 px; main's procedural card 13 pieces, 22 holes.
  - v2 (57ec9e3): clumps of one size, evenly spaced; 8-35 pieces at 128 px. Reads as foliage with sky between.
  - v3 (fb4e81d): clump sizes 0.05-0.15 card widths, pinnate clumps; 15-41 pieces, 17-25 holes at 128 px. Large
    clumps no longer read as one lobed leaf at 30 m.
  - The cost: cover 0.20-0.27 a card (s13 0.36-0.47, main 0.48). Crowns draw 0.71-0.85 of main's opaque pixels
    (s13 0.85-0.98); the small tall band is the thinnest.
  - The renders are in the s14 scratch `cv\pairs-v2\`, `cv\pairs-v3\` (main | s13 | v2 and main | v2 | v3).
- Read #156 (unreal's M_Water samples world XY / `TileM` 4 m and does not read the glb's UVs) and #159.

## Next
1. #158 step 1. **First, the re-review's note 1** (verdict: s13 scratch `rv158b-verdict.md`, every figure there): the
   conifer colour moved. `_branch` pulls to `_opaque_mean(_needles())`, and the redrawn strip moved it (linear red
   +31 %). Pin the target as a constant, main's linear mean (0.0137, 0.0406, 0.0223); test both needle cards
   (procedural and photo) within about 2 % of it; rerun its mutants M1, M2. Then its push conditions: town's sign-off
   on detect's line; post `BROADLEAF_REACH, CONIFER_REACH = 1.18, 1.06` on #158; the fixture's 8 `crown_kinds`;
   D158.1 with notes 2e and 3's corrected figures (1.5 % not 2.7 %; the large-band tail: 331 trees over 1.5x, max
   1.88x); the camera file's note 4. Then the broadleaf cards (no Blender until the coordinator gives a GPU slot):
   - rebase `wip/textures-158b`; restore the tools from `wip/textures-158-scripts`;
   - win back crown opacity to at least 0.9 of main's (`opacity.py`) while 128 px mips keep at least 10 pieces and
     15 holes a card (`sheet.py`). Not yet rendered: more cards per crown (`BROADLEAF_CARDS` 76 to about 100-110,
     the clumps keeping their gaps); then denser card middles (`CLUMP_TRIES`, `CLUMP_CLEAR[0]` about -0.5);
     smaller cards only if plates show from below again;
   - tests: `test_a_leaf_card_is_one_spray_...` fails (leaves_l covers 0.178 < 0.2 with the fake sets). Replace it
     with the property: pieces and holes at a mip level, every leaf inside the circle (kept); then mutation checks;
   - a Blender preview in a GPU slot (`prev158.py` + render_glb, the 5 cameras of `158-leaf-cards.json`), then the
     reviewer on the redo, then the push steps:
     `pushq join textures "#158 ...; fetches LeafSet024/019 into the shared cache (every worktree's regions go stale)"`,
     `wait`; rebase; `tools/fetch_textures.py`, outside any Unreal run; `build changed --jobs 3`;
     `cp build/regions/nursery-lane/manifest.json pipeline/tests/fixtures/nursery-lane.manifest.json`; append D158.1
     (`decisions.py next 158` first, then `index`); full pytest, check, `turn`, push, `done`; tell town and unreal.
   - If the redo stalls: the coordinator's option, the conifer sprays alone, broadleaves on main's procedural cards.
2. #156: the water normal map (generated in textures.py; `M_water` gains `T_water_N` as its glb `normalTexture`),
   tiling every 4 m to agree with M_Water's `TileM` (tell unreal on #156, or write the tile in the manifest); water.py's
   `uv_m` in world phase (u = E - E0, v = N0 - N from world.json's origin) for the glb's own sake; tests with region
   origins off the tile grid; `untextured` stays until unreal changes verify.py.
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
