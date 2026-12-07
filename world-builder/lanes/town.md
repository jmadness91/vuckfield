# Lane: town

Last updated: 2026-12-07
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources
(shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": grow the world region by region (`add-region`, step 3a joins it to `L_uckfield`); order in D33,
  edges per D40 (off buildings).
- World today: `nursery-lane`, `new-town`, `town-centre`, `harlands`, `west-park`, joined; seams continuous.

## Done this session
- #32 region 4 `harlands` (D33; 1a9bfc1, review fixes 0a79b1e): Ridgewood east, 928 buildings, hospital and school
  as site landmarks (`build._landmark_hits`); world walks nursery-lane-to-harlands, roundabout-to-harlands.
  **Unreal check PASS on 253f1a9** (placed, every walk); how it looks is the owner's (STATE ask).
- #10 railway and platforms (D34; 811e1cd, review fixes 681b12b): `rail.py` -> town-centre `rail.glb`: sleepered
  bed and platform on the terrain's own triangles, 3 rail bridges, 895 m2 of platform within 0.08 m of the DSM
  except its east 50 m (#35, which also holds the bed floating on the bridge approaches). #10 stays open until the
  unreal lane's `station` screenshot.
- #32 region 5 `west-park` (dc4d6ee, review fixes ac73783, D40): E 546100-546900 x N 120500-122000, West Park,
  Rocks Park, Bellbrook, the A22 bypass and Copwood roundabout; 663 buildings, 304 road ways, River Uck, 7 bridge
  decks; landmarks Rocks Park Primary School (site) and West Park Pavilion. World walk high-street-to-west-park
  (949 m, seam gap 0.0). OSM shift not applied (best (-1.0, +0.5) gains 2.8 points < D9's 5; #36). No 2009 aerial
  photo covers it. Seed refreshed (41.6 MB, 5 regions).
  - Reviewer: FAIL on dc4d6ee, fixed in ac73783 (D40): river levels and bridge abutments now read the raw DTM up to
    60 m past an edge (`meshes.GroundBeyond`), not the clamped surface. The River Uck had floated 1.5 m and stepped
    1.4 m at the seam; it now meets at 15.02 / 14.88 m, and town-centre's reach is no longer flat at 17.35 m. Rocks
    Road's deck over the A22 ends at 39.5 m, not 35.1 m. The south edge moved off Bellbrook (N 120700 cut it).
    New tests: bridge past the edge, river past the edge, water across every seam.
- pytest 395 passed, check OK, CI green on ac73783; west-park re-review PASS-WITH-UNVERIFIED (no regressions from
  GroundBeyond). Issues: opened #35, #36, #37 (0.15 m water lip at the town-centre|west-park seam); commented on
  #19, #32, #10, #35.
- **UNVERIFIED in Unreal** (no run since 253f1a9; rebuild all):
  - The railway (#10 checklist, with the orchestrator).
  - west-park: its level, `rocks-road` walk (382 m), town-centre `to-west-park` (566 m), world walk
    high-street-to-west-park; screenshots `seam-east-rocks-road`, `seam-east-bell-lane`, aerial; the red school and
    pavilion; the River Uck from its bank at the seam.
  - Every region's water and bridge decks moved with GroundBeyond (town-centre's river ~2.5 m lower, now on its
    channel): existing walks must still pass.

## Next
1. #32 next region per D33/D40: the gap south of town-centre and west of new-town (E 546100-547200 x N 120150-120500
   /120700), or north of the centre (N 122000-122800); pick with a survey, edges off buildings.
2. #20 / #28 / #27 (seam and edge bugs), then #35, #36.
3. Close #10 when the unreal lane's `station` screenshot shows platform and track.

## Blocked / waiting on user
- None of its own; the owner's walks (STATE.md, Owner asks) cover this lane's seams and streets.
