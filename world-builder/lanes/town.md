# Lane: town

Last updated: 2026-12-14 (session 28, handoff at the pause, after #158's context field landed)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement, hedges (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:town`.

## Now
- Paused (the owner's sessions for now). On main, **UNVERIFIED** in Unreal: #157 drives (8fa15a1, `157-drives.json`;
  unreal's cars now stand 0.4-0.7 m short of two of its targets, as given: no action), #158 hedges merged (d575116,
  D158.3: 821 meshes -> 69, no camera file), #158 trees' context (feffef9, D158.4, nothing drawn). The pause's -Full
  checks them.

## Done this session (28, 2026-12-14)
- **#158 hedges merged, d575116 (D158.3):** `hedges.TILE_M` 100 -> 500 m: 2-9 meshes a region (69 in all, was 821);
  the same 1,911,101 triangles, normals changed only on the old 100 m lines. Review rv158 PASS-WITH-NOTES, fixed.
  Gate 11/11 in 10.1 min, 2595 passed in 15 min. Posted the table on #158 (7692061193).
- **#158 trees' context, feffef9 (D158.4):** `trees.with_contexts` (riverside 10 m of water, woods wood/scrub cover,
  street 6 m of a carriageway incl. landmark roads and road decks, garden lawn, field); trees.json `contexts` +
  `context` beside the rows; manifest counts. 32,379 trees: 8.1 / 60.4 / 7.3 / 19.5 / 4.8 %. With it
  `Streets.drawn_near` for textures' #159 bare set (they switch the name). Review rv158ctx PASS-WITH-NOTES, fixed.
  Gate 11/11 in 9.8 min; 2560 passed with VUCKFIELD_TEST_BUILD=0 in 15.3 min, then its 93 build-gated tests passed.
- Budletts' hall flags: measured on the drawn roads.glb 1.9 deg off square (not 9.5): no change (lesson).
- The grass wedge (148-trade-shopfronts view 05): a 2.3 m2 hole between a frontage fill and a band's corner arc;
  more such slivers town-wide: **#173** opened with the plan (pave small holes of `paved_` in `surfaced()`).
- Buildings' #157 ask (drive kinks): the pavements' grading, not the drive mesh: measured, answered (7692928936),
  **#174** opened (smooth drive tops of their own; buildings' D157.6 waits on it, or their stopgap).

## Next
1. **#174 drive tops** (buildings' D157.6 waits): the plan and numbers are in the issue.
2. **#173 the paving's slivers** (the town-centre grass wedge): plan in the issue; camera file `173-<slug>.json`.
3. Then #167, #144, #150, #43, #134, #32.
4. Hedges' look question (#158): from 30 m up the shrub polygons read as flat-topped blocks.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120; hedges' look (#158).
- An Unreal check of `157-drives.json` (8fa15a1), the hedges' re-import (d575116) and trees.json's new fields.
- wip branches: `wip/town-158-merge`, `wip/town-158-context` deleted (merged); 13 older `wip/town-*` wait on #118.
