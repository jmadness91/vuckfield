# Lane: town

Last updated: 2026-12-10
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5: 10 regions joined; region 11 (Budletts) is next, its bbox approved, not started (the owner's pause).
- **UNVERIFIED in Unreal:** #89 (3164c6d, D88; cameras `world-builder/cameras/89-pavement-ends.json`) and #90
  (336e409, D93; cameras `world-builder/cameras/90-driveway-paths.json`). Checks now run in tiers (D89): each camera
  file is shot before and after in one editor run; pairs land in `unreal\Saved\Vuckfield\pairs\<file stem>-<sha>\`.

## Done this session (15, 2026-12-09)
- **#90, D93, 336e409:** a driveway (service=driveway) has no pavement: paving beside one alone is a path, on its own
  ground (`streets.kerbed`, `Streets.kerbed_near`, `kerbside_cap`).
  - FP 12 (440496148) was raised 0.55 m with driveway 714065396 and footway 417724171 fell 0.98 m in 5 m off it
    (harlands 548109/119788); both now lie on the LIDAR ground (0.41 / 0.43 m in 5 m).
  - Town-wide: 143 m^2 of paving stops being a pavement; paths 10 deg steeper than the ground 1,053 -> 1,029 m^2;
    hidden paving, carriageway and kerbs as before (+1 m of kerb).
  - Rejected: every private way (took 502 m^2 off service roads' pavements, e.g. nursery-lane 547482/119849).
  - Built: only harlands, new-town, nursery-lane, town-centre change; one nursery-lane door (547663/119631) comes
    down 0.40 m onto its ground and loses its flight (front_steps 57 -> 56).
  - Reviewer PASS-WITH-NOTES (`scratchpad\rv90`); its fixes are in (slivers, the cap's reach, tests).
  - Blender pairs `previews\e90\after\pairs\` (7; e90-path-east is the done-when's).
  - Scripts in scratchpad `s15\`: m90.py + k90.py (variants on captured inputs), sum90.py, tmoved.py (clusters of
    moved terrain between two builds), cams90.py; main's build before #90 is `s15\main_build\`.
- Budletts' bbox settled with the coordinator (below); its data is fetched to `data/cache/budletts` (not yet
  binned: point classes); the draft definition is a comment on #32.

## Next
1. **Judge #89's and #90's Unreal pairs** from the first check that shoots their camera files; comment on each issue,
   close if they read right (#89's done-when pair: snatts-rocks-junction; #90's: e90-path-east). #90 also: does the
   nursery-lane door (e90-nursery-steps, 547663/119631) read right on its ground, without its old step?
2. **Budletts (region 11), add-region**, approved bbox E 547000-548340 x N 123000-123902 (origin 547670/123450):
   - D40 notes: the A272's houses run on into Five Ash Down; between N 123000 and 124700 only N 123351-123360,
     123901-123904, 123920, 124200, 124280 and 124660+ clear every building. N 123902 passes 1.6 m north of Thimble
     Cottage and 2.9 m south of Greenhayes. E 548350 cuts w551484989 (548348/123825), so E 548340 (ringles-cross's
     N edge E 548340-548350 stays world edge); E 546900 cuts two buildings, so W stays E 547000.
   - Known gaps: Coopers View (only its site, landuse=construction w1160492040 at 547704/123322) and The Bluebells,
     in neither OSM nor the 2020 LIDAR; no 2009 aerial: roofs default (D39). 203 OSM buildings by centroid.
   - Steps: point classes (`tools/point_classes.py budletts`), CI seed (`publish_source_data.py`), definition (draft
     on #32: landmarks The Pig And Butcher, Five Ash Down Village Hall; walks from the seam on London Road
     547426.3/123000 and Coopers Green Road 547747.6/123000), build, `tools/road_floors.py`, reviewer, the join
     (ringles-cross leg `to-budletts` from its pub; world walk `ringles-cross-to-five-ash-down`), and its seam and
     landmark cameras in `world-builder/cameras/32-budletts-join.json` ("issue": 32).

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Eastbourne Road S (548338-548484/119584-119476): is there a pavement? D78 dropped both sides; if yes, a per-line
  override against D78.
- #88 step 2 (cut the ground back from uphill walls) waits on the owner's look at the blank uphill walls.
- Direction choices for the owner: #99 (outbuildings from the LIDAR) and #42 (pavements on bridge decks, or none).
- #101 (wedge gaps at bends) is open, not started.
