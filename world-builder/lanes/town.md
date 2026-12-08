# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 8 regions joined. #32 (the strip west of nursery-lane) waits behind #19, per the
  coordinator.
- Main verified in Unreal up to 1b8bfac (#49 rails D56 and #40 grading D58 PASS). **UNVERIFIED in Unreal:**
  fa9beba, the #65 fix (D61): every region's terrain near pavements, and what stands on it.

## Done this session (sixth town session, 2026-12-08)
- **#40 closed** on the unreal lane's check of 1b8bfac (pair `pavements-d58-1b8bfac\00`: Rocks Road clean).
- **#65** fixed in fa9beba (D61), left open for its Unreal shots. Grading now:
  - works on the terrain's triangles, not its cells;
  - lowers no road below its triangle's lowest point;
  - leaves no path steeper than 1:1 or than it was;
  - lowers ground behind a pavement only as far as the pavement needs to show;
  - leaves the world's edge as it was.
- #65 measured, D58 -> D61 (eight regions):
  - hidden paving 415 -> 484 m^2;
  - paving newly over 1:2 / 1:1: 247 / 12 -> 150 / 0 m^2;
  - tarmac newly over 1:5: 59 -> 4 m^2, none lower than D58;
  - new >45 deg terrain 1,200 -> 886 m^2;
  - vertices lowered on or past the world's edge: 602 -> 0;
  - new built-data test `test_hardly_any_paving_lies_under_the_ground_drawn`.
- #65 review PASS-WITH-UNVERIFIED; all its findings fixed before the push.
  - The decision was renumbered to D61 (buildings took D60).
  - Waves stay at town-centre 547513/121791, mostly the ungraded ground: the road is #19, the steps #67 (new).
- **#19** measured: 7,420 m^2 of carriageway over 15 deg (2,248 over 25), 92 % across the road, 123 clusters.
  - Numbers, clusters and the probe of sideways shifts are on #19.
  - The coordinator chose option (c).
- Tools in the session scratchpad `s6/`:
  - `capture.py`: the build's grading inputs, pickled per region;
  - `evalgrade.py`: grade any variant and measure it;
  - `measure19.py`, `shift19.py`: the #19 measure and the shift probe.

## Next
1. **#19, option (c), step (b) first** (coordinator, 2026-12-08). Level each carriageway's bed across the road,
   reusing D58/D61's grading, as its own decision:
   - the carriageway's ground goes level across (to its centreline's height, or a small crossfall), banks beyond it
     adjust, within a limit;
   - measure before and after: carriageway over 15 / 25 deg (`s6/measure19.py`), hidden paving, kerbs, seams;
   - review, then ask the unreal lane for a pair of Belmont Road (547033/121237), Eastbourne Road
     (548406/119532, 547968/119821) and Rocks Road (546636/121727).
   - Step (a), snapping roads to the LIDAR, comes later, only where a shot shows a road beside its real one.
2. **#65**: close once the unreal lane's check of fa9beba shows its spots, against the befores on 1b8bfac:
   - town-centre 547311/120889 (the road) and 547024/121239 (the path);
   - the kept patches: 547513/121791 and nursery-lane 547541/119631.
3. **#32**: the strip E 547000-547400 x N 119500-120150. It has 138 buildings, 14 of them hanging off nursery-lane's
   edge, and 30 Red Clover Road, which no region draws. Seed CI first (add-region 1a). Then #42, #43, #60, #35, #36,
   #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Owner: Hempstead Lane's low rail is 3-4 cm proud of the road. Keep it, or shape the road to the rails (#51, D56)?
- Owner: #64, grade the terrain under the station's track (as D58 does under pavements)?
- Owner, after #65's check: should paths be graded to at most 1:1 (as now), or 1:2, which buries 88 m^2 more
  pavement? The deciding shot is town-centre 547024/121239.
