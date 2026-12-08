# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 8 regions joined (ridgewood added, Unreal PASS on 4bc4d60). Next per D33: the strip west of
  nursery-lane (#32), not started.
- Main verified in Unreal up to 1b8bfac (#49 rails D56 and #40 grading D58 PASS; #40 closed). **UNVERIFIED in
  Unreal:** the #65 fix (D61; every region's terrain near pavements, and what stands on it).

## Done this session (sixth town session, 2026-12-08)
- **#40 closed** on the unreal lane's check of 1b8bfac (pair `pavements-d58-1b8bfac\00`: Rocks Road clean).
- **#65** (D61): grading works on triangles; no road below its triangle's lowest point, paths no steeper than 1:1
  or than they were, the ground behind a pavement lowered only as far as it needs, the world's edge untouched.
  Hidden paving 415 -> 484 m^2; paving newly over 1:2 / 1:1: 247 / 12 -> 150 / 0 m^2; tarmac newly over 1:5:
  59 -> 4 m^2, none lower than D58; new >45 deg terrain 1,200 -> 886 m^2; world edge 602 -> 0 vertices. New
  built-data test bounds hidden paving. Variants measured with `s6/evalgrade.py` from captured build inputs.
  Review PASS-WITH-UNVERIFIED; its fixes are in (D60 -> D61, no needless lowering, bounded path rounds, tighter
  test). Waves stay at town-centre 547513/121791 (High Street below Regency Terrace), mostly the ungraded ground.
- Rocks Road's carriageway on the bank (69 m^2 over 20 deg, up to 51 deg): pre-D58, added to #19 (now p2).

## Next
1. **#65**: pushed; close once the unreal lane's check shows the spots (befores shot on 1b8bfac:
   town-centre 547311/120889 road, 547024/121239 path; kept 547513/121791, nursery-lane 547541/119631).
2. **#19** (p2, ahead of #32 per the coordinator): roads on the LIDAR's carriageway, not the bank (Rocks Road: 69 m^2
   over 20 deg, up to 51 deg). Measure first (carriageway over 15 / 25 deg in the ungraded ground, all regions, worst
   clusters), message main, then choose a per-road shift or snapping to LIDAR road edges and record it.
3. **#32**: the strip E 547000-547400 x N 119500-120150 (138 buildings, 14 hanging off nursery-lane's edge, and
   30 Red Clover Road drawn by none). Seed CI first (add-region 1a).
4. Then #42, #43, #60, #35, #36; #27 (D55: a landmark road highlighted on both sides of every seam); #64 waits on
   the owner.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Owner: Hempstead Lane's low rail 3-4 cm proud of the road, or shape the road to the rails (#51, D56)?
- Owner: #64, grade the terrain under the station's track (as D58 does under pavements)?
