# Lane: town

Last updated: 2026-12-11
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#101 (with #137) is on main as bea8291** (D101.1), UNVERIFIED in Unreal. It needs a -Quick of
  `world-builder/cameras/101-bend-wedges.json` (8 views).
- **#127 step 2, town's part (`Streets.paved_by`, D127.2 to record):** designed, posted on #127, ported, 19 of 19
  mutants killed. On branch **`wip/town-127`** (5f25717, on bea8291). Not built, not reviewed, not on main.
  - It waits on the textures lane's answers to three questions on #127 (a: `PAVED_MATERIALS` with kerb / edge
    skirts; b: the shop rule, 8 m from a shop; c: the rural rule now, or tags only until #134). It can be pushed with
    the defaults first: nothing drawn changes.

## Done this session (19, 2026-12-11)
- **bea8291, #101 + #137 (D101.1)** pushed. It was rebased onto 8c759dc and built with `--jobs 1` during the -Full
  (29.5 min).
  - Measured against 8c759dc's build (the unreal lane's), the numbers held: 65 fills; paving +15.57 harlands,
    +12.97 town-centre, +12.83 nursery-lane, +10.40 west-park, -1.54 hempstead; 8 terrain vertices; 1 tree.
  - Buildings' geometry, manifest counts, water and walks were unchanged.
  - Full pytest on 8c759dc + #101: 1,593 passed, 7 skipped; check.py OK. #101 and #137 closed.
- **#127 step 2 design** (comment on #127), measured on every region's captures with a prototype.
  - The partition holds to 3e-8 m^2.
  - Rule areas are grown 5 cm and cut on a 1 mm grid. Without that, GEOS read a false 38 m^2 overlap.
  - The shop rule changed from "fills + touched bands": that was 30 % of town-centre.
  - The rural rule works in 10 m pieces from the way's first node, so seams agree.
- **#140 opened (p3):** the world's outer edge stands 0.13-0.20 m (median) and up to 3 m over the surround, by #17's
  design (ring vertices every 25 m). This is budletts' Thimble Cottage lip.
- Scripts are in the scratchpad `...\e2f3177e-...\scratchpad\town-s19\`:
  - `proto\`: the prototype package;
  - `m127.py`: the partition per region, `--town` for the rural rule;
  - `mesh127b.py`, `crack127.py`, `probe127.py`: the meshing against the old mesh;
  - `mut127.py`: the mutation spec;
  - `rv127_brief.md`: the review brief;
  - `lip.py`: the edge over the surround;
  - `base127\`: the #101 build, as #127's baseline;
  - `wt127\`: a git worktree of `wip/town-127`. Remove it with `git worktree remove` when done.

## Next
1. **#127 step 2:** build `wip/town-127` (every region), then measure against `base127`. If main's pipeline
   has moved since bea8291 (buildings' #59 was queued at 01:25), rebuild the baseline from main first:
   - roads.glb's paving top within 0.01 m^2;
   - skirts the same;
   - everything else byte-identical;
   - `paved_by_error_m2` under 1e-6.
   Then the reviewer (`rv127_brief.md`), D127.2 (draft `d127_2.md`), and push through pushq. No camera file: nothing
   drawn changes.
2. **#97, the Framfield Road terrace;** then **#43** (town-centre's 7 m offset, six houses); **#134** (paths flush,
   on `paved_by`); then the next region (#32).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
- The textures lane, via the coordinator: #127's questions a, b and c.
