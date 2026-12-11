# Lane: town

Last updated: 2026-12-11
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#127 step 2, town's part, is on main as cb9505d (D127.2).** `Streets.paved_by` and `paved_meshes`. Nothing drawn
  changes until the textures lane sets `PAVED_MATERIALS` / `SKIRT_MATERIALS`. UNVERIFIED in Unreal: the next -Quick
  should show no change.
  - The textures lane agreed a, b and c (#127). Their materials step is on `wip/textures-127b`.
- **#101 (+#137) is on main as bea8291 (D101.1)**, waiting for the -Quick of `101-bend-wedges.json`.

## Done this session (19, 2026-12-11)
- **bea8291: #101 + #137 (D101.1).**
  - Rebased onto 8c759dc and built with `--jobs 1` during the -Full (29.5 min).
  - Against 8c759dc's build the numbers held: 65 fills; paving +15.57 harlands, +12.97 town-centre, +12.83
    nursery-lane, +10.40 west-park, -1.54 hempstead; 8 terrain vertices; 1 tree.
  - Full pytest: 1,593 passed. #101 and #137 closed.
- **cb9505d: #127 step 2 (D127.2).**
  - Designed, prototyped and measured on the captures; posted on #127, twice.
  - Review rv127: FAIL, FAIL, then PASS-WITH-NOTES. The fixes:
    - the pieces made disjoint (harlands and west-park overlapped by 1e-4 m^2);
    - slivers absorbed;
    - per-segment rural pieces (warped seam ways);
    - the shop mitre limited (it reached 28 m);
    - skirts keyed by piece;
    - `Ground.in_town`, so the captures can still pickle the plan;
    - zero-area faces dropped (1.2 m of ridgewood's skirt).
  - Mutants: 38 of 38.
  - Full pytest on 045b912 + #127: 1,676 passed; check.py OK.
  - About 50 m of pavement-edge skirt that main had lost is now drawn (hempstead 20 m, budletts
    9.5 m). Cameras: `127-paved-by.json`, UNVERIFIED.
- **#140 opened (p3):** the world's outer edge stands up to 3 m over the surround (#17's 25 m ring vertices).
- **#143 opened (p3):** the same zero-area-face guard for the tarmac and landmarks (`_top`).
- **#142 opened (p3):** `paved_by`'s thin strips (86, 46.6 m), and a 4.3 cm gap at ringles-cross. These must be fixed
  before the textures lane gives the pieces their own materials.
- Scripts are in the scratchpad `...\e2f3177e-...\scratchpad\town-s19\`:
  - `m127.py --town`: the partition on the captures, 40 s;
  - `mesh127b.py`, `crack127.py`;
  - `mut127b.py`: the 38 mutants;
  - `rv127\`: the review, including `rv_cmp.py`, base against candidate skirts;
  - `lip.py`: #140;
  - `base127\`: the bea8291 build.
  - Delete the scratch worktree `wt127` with `git worktree remove` (its branch `wip/town-127` can go once cb9505d is
    verified).

## Next
1. **#97, the Framfield Road terrace** (hempstead 547903/120761): a retaining edge, or no pavement where the ground
   beside it climbs over 1 m.
2. **#142**, before the textures lane's materials; **#143**; **#43** (town-centre's 7 m offset, six houses); **#134** (paths
   flush, on `paved_by["path"]`); then the next region (#32).

3. **Budletts' point classes** (from buildings' #59, coordinator 03:20): its cached classes were cut for the
   bbox before D32.2 (2060 x 2936 cells; the tool now makes 2056 x 2956). Read fa6d41a..dd94cef (sources.py,
   `tools/point_classes.py`, `tools/publish_source_data.py`). Open an issue if they should be remade; remaking
   them moves budletts' outlines.
4. Review textures' #127 push. It changes `_skirt` (both callers) for the kerb UVs.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
