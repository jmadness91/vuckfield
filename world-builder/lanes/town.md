# Lane: town

Last updated: 2026-12-07
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources
(shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": grow the world region by region (`add-region`, step 3a joins it to `L_uckfield`); order in D33,
  edges per D40 (off buildings). Six regions joined; seams continuous (terrain, roads, buildings, water).

## Done this session (second town session of 2026-12-07)
- #20 closed: ground past the world's edge (D41; 4c4184c, review fixes 1d7e7d2, test tightened in 61de910).
  - Each region draws its own 2 m grid, carried on past its edge, under its buildings that hang over the world's
    outer edge: up to 10.0 m as drawn, 31 buildings. This "apron" goes 2 m round them, with a 3 m skirt round its
    open edge.
  - Walls stand on the lowest ground along them, read through `GroundBeyond`. Past the edge, `GroundBeyond` is now
    that grid, not the raw DTM, and stops where the DTM raster stops (8 m at nursery-lane's old cache).
  - The Police Station at the town-centre|new-town seam no longer floats 0.5 m.
  - `world.build` refuses an apron that lies in a newer region.
- #28 closed: a deck is drawn whole and cut exactly on the region's edge, with a cap on the cut (D43; 61de910,
  472ab1d). The proof is a synthetic slanted seam bridge, since no real bridge crosses a seam. Rocks Road's deck
  now ends capped on west-park's west edge.
- #37 closed: a river's level is pinned where it crosses a seam with a world neighbour (D43). The River Uck at
  town-centre|west-park is 14.808 m on both sides, every vertex equal (it was 14.89 / 15.03). The test now checks
  vertex by vertex to 0.05 m. Outer edges get no pin.
- #32: region 6 `ringles-cross` (dda8e77 definition by the cartographer, 581a186 join).
  - E 546900-548350 x N 122000-123000: London Road to the Ringles Cross pub, Lealands Drive, Manor Park, Views Wood.
  - 869 buildings; landmarks the Ringles Cross pub and Margaret House.
  - World walk high-street-to-ringles-cross: 660 m, seam gap 0.0. The generated seam tests pass.
  - Surround rebuilt for six regions; CI seed refreshed (55.2 MB).
  - Survey (OSM `/map`; Overpass down): it beat east of the centre, 614 buildings to 587.
- Reviewers (all PASS-WITH-UNVERIFIED):
  - #20: twice; fixed the Police Station float, added the skirt and the raster limit, tightened the tests.
  - #28/#37: twice; pins only at seams, symmetric windows, the deck cap, the vertex-wise test.
  - ringles-cross: once.
- Issues opened: #39 (rail ends square at an edge), #42 (a bridge road's pavements drawn under its deck), #43 (one
  OSM shift per region: ringles-cross's two estates are 2.2 m apart), #44 (water up to 2 m above its bank), #45
  (trees on pavements).
- pytest 410 passed, check OK, CI green up to 472ab1d.
- **UNVERIFIED in Unreal** (the last Unreal check was 27273e0, before 1d7e7d2). Rebuild all, then check:
  - ringles-cross:
    - its level, the walks london-road (504 m) and town-centre to-ringles-cross (156 m), and the world walk
      high-street-to-ringles-cross (660 m);
    - screenshots seam-south-london-road, seam-south-browns-lane, aerial;
    - the pub and Margaret House red.
  - Aprons, their skirts and the buildings on them against the surround:
    - town-centre's N 122000 edge and nursery-lane's west edge;
    - ringles-cross N 122000 at E 547900-548350, where three half-semis stand: their other halves are drawn by
      nobody until the region east of the centre lands.
  - Water: the River Uck seam at E 546900, N 120836-120845, no lip.
  - Rocks Road's deck cap at E 546100.
  - Every older walk still passes; town-centre and west-park were rebuilt.

## Next
1. #32: the next region per D33 is east of the centre, E 547900-548700 x N 120700-122000, abutting town-centre,
   harlands and ringles-cross. Its north edge stays N 122000; it draws the four buildings no region draws now.
   Rebuild ringles-cross after it (its aprons there go stale).
2. #43 (shift per estate), #44 (water above banks), #42, #39, then #35, #36.
3. Close #10 when the unreal lane's `station` screenshot shows platform and track.

## Blocked / waiting on user
- None of its own; the owner's walks (STATE.md, Owner asks) cover this lane's seams and streets.
