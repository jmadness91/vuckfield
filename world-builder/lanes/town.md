# Lane: town

Last updated: 2026-12-07
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources
(shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": grow the world region by region (`add-region`, step 3a joins it to `L_uckfield`).
- World today: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, joined (D20-D22); seams continuous.

## Done this session
- (lane created 2026-12-07, D31; history before that is in git log and decisions D1-D30)

## Next
1. #32 the next regions toward M5's exit walk (Ridgewood to the High Street and the station): pick them with the
   `cartographer`, add with `add-region`; refresh the CI seed (`pipeline/tools/publish_source_data.py`).
2. #10 the railway line and station platforms (the M5 exit walk ends at the station).
3. Seam and edge bugs as regions are added: #20, #28, #27.

## Blocked / waiting on user
- None of its own; the owner's walk (STATE.md, Owner asks) covers this lane's seams and streets.
