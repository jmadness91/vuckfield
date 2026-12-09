# Lane: town

Last updated: 2026-12-09
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5: 10 regions joined; forge-rise and #75 (D85) verified in Unreal (57152eb, e72882f PASS); #32's region-10 step closed.
- **UNVERIFIED in Unreal:** #89 (3164c6d, D88): roads.glb in all 10 regions, terrain.glb in 4, buildings.glb in 3.
- The unreal lane is changing the testing process: a quick tier per batch, a full tier daily, and cameras committed
  with each change. The coordinator gives the next session the camera format.

## Done this session (14, 2026-12-09)
- **#89, D88, 3164c6d:** a band that ends with nothing past it ramps down to the road over its last 1.5 m
  (`streets.band_ends`, `_ramp_share`, `_ramped`); grading takes the ramp's share of its verge.
  - 595 ends town-wide. Face across an end over 2 cm: 595 -> 0. Kerb at an end over 2 cm: 591 -> 5 (cross-slope
    sampling; one bank end at 3.6 cm).
  - Not ends: notches at bends (#101), North Row's width step, footways off an end's corner, a sidewalk carrying on.
  - Built against main d7b9ad7's own build:
    - 4 sills down 3.7-9.2 cm onto ramped paving (D86), and 2 short flights gone;
    - 17 terrain vertices lowered (at most 0.27 m), none raised;
    - 2 no-room strip ends already in a bank sit 12 cm deeper (harlands 547931/119838, west-park 546797/121660).
  - Reviewer: PASS-WITH-NOTES (scratchpad `rv89`); its three medium findings were fixed and tested. Scripts are in
    scratchpad `s14\` (`glbends.py` reads ends on built glbs; `bldcmp.py`, `terrcmp.py` compare two builds).
  - Blender pairs (before the review fixes): `previews\e89\after\pairs\`, at the unreal lane's
    `before-89-57152eb` cameras (8; those befores lack #75).
  - `origin/wip/town-89` is superseded by 3164c6d. Deleting it was refused here; leave it or ask the owner.
- **#42 commented:** six road decks have their pavements on the ground beside the deck (553 m^2). Owner's choice.
- **#101 opened:** wedge gaps on the outside of bends between two ways; 36 caps keep block faces.
- **#32:** region 10's step closed on 57152eb's PASS.

## Next
1. **Judge #89's Unreal pairs** at the 8 e89 cameras, from the next check, which the coordinator relays. The done-when's
   pair is e89-snatts-rocks-junction. Comment on #89; close it if it reads right.
2. **#90:** the path ramp at 548109/119788.
   - Footway 417724171 runs 3 m from a driveway (714065396). It is levelled with the driveway as a pavement (+0.6 m),
     and footway 440496148 leaves it at 1:2: the walk drops 0.91 m in 5 m.
   - Decide first: is a mapped footway beside a driveway a pavement to level (D66)?
   - Then a longer, gentler ramp, measured with `tools/street_ground.py` on every surface and on what stands on the
     ground.
3. **Budletts:**
   - Settle the north edge per D40 first: nothing between N 123650 and 123860 clears every building, so look further
     north.
   - Record Coopers View and The Bluebells as known gaps (in neither OSM nor the 2020 LIDAR).
   - No aerial covers it, so roofs default.
   - Send the coordinator the bbox, then add-region, CI seed first.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Eastbourne Road S (548338-548484/119584-119476): is there a pavement? D78 dropped both sides; if yes, a per-line
  override against D78.
- #88 step 2 (cut the ground back from uphill walls) waits on the owner's look at the blank uphill walls.
- Direction choices for the owner: #99 (outbuildings from the LIDAR) and #42 (pavements on bridge decks, or none).
