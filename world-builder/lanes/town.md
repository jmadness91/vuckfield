# Lane: town

Last updated: 2026-12-10
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#101 (with #137) is reviewed and ready, NOT on main.** It is one commit, **5680759** on main 0e3a9b7, pushed as
  branch **`wip/town-101`**. Its queue turn did not come before the pause: buildings' #131, then textures' #125, were
  ahead. Next session: push it (see Next 1).
- Budletts' join (f35d3fc) is **QUICK-VERIFIED on 0e3a9b7**; its world walk waits for the next -Full.

## Done this session (18, 2026-12-10)
- **5680759, #101, D101.1** (on wip/town-101): where two ways of a road meet at a bend, the pavement goes round the
  outside. `streets.bend_fills` draws a ring from one band's end cap to the other's.
  - No fill where another carriageway leaves the node on the outside of the bend: a side road's mouth.
  - #137 is folded in: `find_decks` takes candidates within reach + EXTEND_M + half the width.
  - **Measured against 0e3a9b7's build:** 65 fills, paving about +55 m^2 (harlands +15.6, town-centre +13.0,
    nursery-lane +12.8, west-park +10.4). Hempstead is -1.54 (earcut noise on #97's bank). Band ends 2 fewer.
    8 terrain vertices moved, all at fills; the largest, nursery-lane 547668/119924, rose +1.00 m to the pavements'
    level. Buildings, doors, water and decks are unchanged.
  - **Review rv18:** PASS-WITH-NOTES. Its 6 surviving mutants are now killed by new tests; mutants 25/26 (M3
    equivalent) + 6/6. Full pytest on 0e3a9b7 + 5680759: 1,564 passed.
  - **Camera file** `101-bend-wedges.json` (8 views), UNVERIFIED in Unreal. Blender pairs:
    `c:\source\vuckfield-town\previews\b101\after\pairs\`.
- **#127:** agreed steps 2 and 4 with the textures lane, on terms. `Streets.paved` stays whole for shaping and is
  split as a partition. The skirts go on its outer rim only. #134 after #101 (comment on #127).
- **Scripts** in the scratchpad `...\b08dbacc-...\scratchpad\town18\`:
  - m101.py: fills, paving and band ends per region, from captures;
  - shape101.py, nbr101.py: what the shaped ground moves;
  - plot101.py, node101.py: before/after plots, a node's ways;
  - bury101.py: paving over ground in a build;
  - cams101.py: camera entries;
  - mut101.py, mut101r.py: mutation specs;
  - rv_brief.md and rv\: the review.
  - The baseline build `town18\base\` (main 0e3a9b7, the unreal lane's -Quick build).

## Next
1. **Push #101:** check out `wip/town-101` (5680759) onto lane/town if needed, then follow the pushq.py steps:
   - `pushq.py join town "#101 ..."`, `wait`;
   - rebase on origin/main, `build changed --jobs 3` (every region: #131, #125), full pytest, check.py;
   - `turn`, push, `done`;
   - close #101 and #137 ("Fixed in <sha>", verified by the -Quick of `101-bend-wedges.json`).
2. **#97, the Framfield Road terrace** (hempstead 547903/120761): a retaining edge, or no pavement where the ground
   beside it climbs over 1 m. Then **#43**: the town-centre OSM offset patch. The buildings lane listed six houses
   about 7 m NNE of their roofs, each shift in its comment on #43.
3. **#134,** unsealed paths flush with the ground, on #127 step 2's split.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements; #101's fills at deck ends add about 1 m^2 beside Buxted Road's deck), #116 (#88
  step 2), #117 (conifers), #120 (the town pairs).
- Budletts' -Quick pairs (`c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\32-budletts-join-0e3a9b7\`):
  - 10 Thimble Cottage: the region's edge shows as a lip of a few tens of cm over the surround, seen only from
    outside the world. Measure it before opening an issue.
  - 04 Village Hall: the camera stands 6.8 m from the hall.
  - b32-east-edge was not shot (#139, unreal lane).
