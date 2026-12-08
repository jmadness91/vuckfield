# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 8 regions joined. #32 (the strip west of nursery-lane) is next.
- Main verified in Unreal up to 5956fe6 (fa9beba's #65 D61 PASS). **UNVERIFIED in Unreal:** b95fe0b, #19 step (b)
  (D66): every region's terrain under and near streets, and what stands on it.

## Done this session (seventh town session, 2026-12-08)
- **#65 closed** on the unreal lane's check of fa9beba (pairs `grading-d61-fa9beba\`). Its two new spots, measured
  under D66: the Mill Lane island's hidden paving 3.5 -> 2.1 m^2 (0.20 -> 0.06 m deep, its west tip clear); the
  nursery-lane bank's steepest face 52 -> 43 deg, but its crease 28 -> 40 deg (547539/119639; an issue if D66's
  shot shows it).
- **#19 step (b)** as D66 (b95fe0b). `streets.shape`:
  - `levelled`: each street level across, kerb to kerb and to the back of its pavements, at most 1 m up or down;
  - D61's grading on that;
  - `banked`: the open ground round it follows;
  - nothing rises under a building, water or a deck; levelling and banks hold paths to 1:2.
- #19 measured on the eight regions (main -> D66, `tools/street_ground.py`):
  - carriageway over 15 / 25 deg 6,445 / 1,638 -> 1,265 / 275 m^2 (as built 1,273 / 278); clusters 122 -> 32;
  - hidden paving 484 -> 290 m^2; kerbs off by > 0.1 m 8.7 -> 1.6 km; new >45 deg terrain 886 -> 170 m^2;
  - paths newly over 1:2 76 -> 98 m^2; pavements by a house front the fill stops at 74 -> 214 m^2;
  - seams |dz| = 0; manifests' counts (front doors) as main's.
- Review FAIL (the fill buried 166 house fronts, 3 doors), fixed; re-review PASS-WITH-UNVERIFIED: two spot
  figures corrected, two test gaps closed; still unpinned by tests: banked's spare clamp and its path rule's
  reference, "or than it was", and the torn case.
- New: `pipeline/tools/street_ground.py` (capture, measure, summary, seams), and two lessons.

## Next
1. **#19** (and #73, D66's leftovers): after the unreal lane's check of b95fe0b, judge the pairs:
   - Belmont Road 547033/121237, Eastbourne Road 548406/119532 and 547968/119821, Rocks Road 546636/121727;
   - where a house front stops the fill: harlands 547890/120506 (a road edge 15 -> 44 deg, the pavement 0.81 m below
     the road), new-town 547778/120435; and the nursery-lane crease 547539/119639 (28 -> 40 deg).
   - Step (a), snapping a road to the LIDAR, only where a shot shows one still beside its real one. Still steep:
     Rocks Road 546637/121727, Eastbourne Road 548410/119528, Bird in Eye Hill 548674/120974 (the 1 m limit).
2. **#32**: the strip E 547000-547400 x N 119500-120150. It has 138 buildings, 14 of them hanging off nursery-lane's
   edge, and 30 Red Clover Road, which no region draws. Seed CI first (add-region 1a).
3. Then #68, #42, #43, #60, #35, #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Owner: Hempstead Lane's low rail is 3-4 cm proud of the road. Keep it, or shape the road to the rails (#51, D56)?
- Owner: #64, grade the terrain under the station's track (as D58 does under pavements)?
- Owner: should D61 grade paths to at most 1:1 (as now), or 1:2, which buries 88 m^2 more pavement? The deciding
  shot is `grading-d61-fa9beba\01` (town-centre 547024/121239). D66's own levelling holds paths to 1:2 already.
