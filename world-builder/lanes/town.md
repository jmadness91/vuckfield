# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 8 regions joined (ridgewood added, Unreal PASS on 4bc4d60). Next per D33: the strip west of
  nursery-lane (#32), not started.
- The D52/D53 batch passed the Unreal check of 2db228e. **UNVERIFIED in Unreal:** 0c1cec9 (#49 review fixes, D56;
  rail.glb in town-centre and hempstead) and the #40 grading push (D58; every region's terrain and what stands on it).

## Done this session (fifth town session, 2026-12-08)
- **#49 closed** (D56): 2db228e, review FAIL, fixes 0c1cec9, re-review PASS-WITH-UNVERIFIED.
  - Track level = highest ground within 0.95 m of the centre, smoothed along the track over 5 m and across joints.
    The bed is conformed in three strips (level in the middle); the ground shows through it nowhere (was 332 m^2).
  - Off a deck, 1:1.5 ballast shoulders replace walls up to 1.14 m; the slab is per point; wing walls at deck ends.
  - Hempstead Lane: rails sink to the road along 8 m ramps, twist capped at 4 cm; the low rail stands 3-4 cm proud.
  - Rails every 0.5 m. Seams share every rail vertex (new real-data seam test).
- **#40** (D58), 51babc8: the ground under and behind pavements beside a kerb is graded down to them, at most 1 m.
  Hidden paving 8,757 -> 413 m^2 (over 0.3 m: 2,288 -> 78); Rocks Road's back edge renders clean. Review
  PASS-WITH-UNVERIFIED (seams, kerbs, water, rail, trees, buildings unharmed). Left open until the Unreal shot.
- **Issues opened**: #64 (the station track and platform ride a 0.54 m hump in the 2 m terrain, E 547504), #65
  (D58's side effects: split paths up to 59 deg, carriageway edges sagging up to 0.84 m, new cliffs, world-edge
  vertices, no built-data test of hidden paving, a collapsed line in streets.pavements).
- **Went wrong**: D56's first version buried rails between the bed's vertices (review FAIL); my measure sampled
  only vertices. Lesson: sample a surface densely, not at its vertices, when two meshes must meet.

## Next
1. **#65**: grading must not tilt paths or lower carriageway vertices (grade only vertices whose cells hold no
   carriageway and whose paving lies wholly within the kerb reach); a built-data test bounding hidden paving.
   Then close #40 once the unreal lane's shot of west-park `seam-east-rocks-road` shows a clean edge.
2. **#32**: the strip E 547000-547400 x N 119500-120150 (138 buildings, 14 hanging off nursery-lane's edge, and
   30 Red Clover Road drawn by none). Seed CI first (add-region 1a).
3. Then #64, #42, #43, #60, #35, #36; #27 (D55: a landmark road highlighted on both sides of every seam).

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Owner: Hempstead Lane's low rail 3-4 cm proud of the road, or shape the road to the rails (#51, D56)?
- Owner: #64, grade the terrain under the station's track (as D58 does under pavements)?
