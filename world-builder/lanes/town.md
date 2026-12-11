# Lane: town

Last updated: 2026-12-11
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#142 is on main as aab1252 (D142.1).** It is UNVERIFIED in Unreal. Its cameras are `142-strips.json`: both views
  should look as before, because every piece is still drawn in `paving`.
- **The textures lane's #127 step 2 materials** (`wip/textures-127c`) were reviewed from the town side: PASS, with one
  note on #127 (footbridge decks drawn in asphalt whatever their surface). They push next, after #142.
- #127 step 2's own part (cb9505d) is QUICK-VERIFIED on 73a3168: nothing new drawn.

## Done this session (20, 2026-12-11)
- **aab1252: #142 (D142.1).** `paved_by` gives each piece's strips to the piece whose body they run along.
  - A strip is what an opening by a 10 cm disc takes. It moves if it runs along the other body 1.5 x as far as along
    its own.
  - Strips are moved in the rules' areas on the 1 mm grid, and the pieces are cut again.
  - The pieces are cut 10 m past the region's edge, then clipped.
  - Strips (rv127's measure): 86 / 46.6 m -> 5 / 1.42 m (corner tips). 90 places, 1.67 m^2 changed piece.
  - Partition error at most 1.9e-8 m^2. Seams match. Tarmac and skirts identical. Sub-mm slits 778 -> 825 (#145).
  - Review rv142: PASS-WITH-NOTES, notes fixed.
    - There was no 4.3 cm gap in main: rv127's crack measure had read a T-junction.
    - D127.2's fallback for a sliver beside no body is restored.
  - Mutants: 21 of 21 killed. Gate: build changed (11 regions), full pytest 1,719 passed (7 skipped), check.py OK.
- **#144 opened (p3):** at budletts' Buxted Road bridge (548253/123576) the ground stands up to 8 cm over the deck's
  first 0.8 m. The unreal lane's pair `127-paved-by-73a3168\04_budletts-buxted-road.jpg` shows grass through the
  carriageway. It predates #127.
- **#145 opened (p3):** `_top`'s `sliver_free` drops thin earcut triangles that are part of the polygon, leaving
  sub-mm slits: hundreds a region, from rv142.
- **Budletts' point classes: no remake needed.**
  - `outlines.load` and `load_tops` read each raster by its own transform, and both rasters cover the bbox.
  - The draft cut (to 548404/123966) and the tool's (548414/123964) lie on one 0.5 m lattice, so a remake gives the
    same cells inside the region. No issue opened.
  - Budletts' `dtm_1m.tif` is also the draft's: it reaches 54 m past the east edge, not 64. Nothing has needed more.
- **b32-east-edge** (`pairs\32-budletts-join-73a3168\11_b32-east-edge.jpg`): the house past budletts' east edge
  stands on the region's ground. The faint line across the field behind it may be #140's outer-edge lip.
- Scripts are in the scratchpad `...\e2f3177e-...\scratchpad\town-s20\`:
  - on the captures: `m142.py`, `cap142b.py` + `r142.py` (paved_by alone in 15 s), `strips142.py`, `seam142.py`,
    `diff142.py`, `passes142.py`, `neardup.py`;
  - on builds: `cmp142.py` (rv127's rv_cmp), `crackdiff.py`, `newedges.py`, `holes142.py`, `zat.py`;
  - for #144: `overroad.py`, `glbspot.py`.
  - The review's own scripts are in `scratchpad\rv142\`. `wip/town-142` and `wip/town-127` can go once aab1252 is
    verified.

## Next
1. **#97, the Framfield Road terrace** (hempstead 547903/120761): a retaining edge, or no pavement where the ground
   beside it climbs over 1 m.
2. **#143 and #145 together:** both are `_top`'s sliver guards; #145 suggests a constrained Delaunay triangulation.
   Each changes every surface's mesh, so each is its own push. Then **#144**, the Buxted Road deck end.
3. **#43** (town-centre's 7 m offset, six houses); **#134** (paths flush, on `paved_by["path"]`); then the next region
   (#32).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
