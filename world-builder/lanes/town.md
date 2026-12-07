# Lane: town

Last updated: 2026-12-07
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": seven regions joined (hempstead added); next per D33 is Ridgewood south of N 119500.
- #10 waits on the unreal lane's `station` screenshot.

## Done this session (third town session of 2026-12-07)
- #10 station platform, after the owner's screenshots (c42b6ae, D45; review FAIL, fixes 9b6ec44, D46):
  - tarmac top; a 1.2 m coping strip from the platform's real edge (white line, coping, tactile, yellow line);
  - brick walls hung from the drawn top's own outline (no fin, no slit); concrete underside;
  - top 0.89 m over the drawn near rail's head (97 % of the full-height edge within 865-915 mm), still
    +0.04-0.09 m over the DSM west of E 547430;
  - a 1:12 access ramp where the High Street footway arrives (its foot follows the ground, 2 cm over the paving);
  - a 1:8 end ramp at the east end; platforms stay 2 cm over any paving under them;
  - the bed 2 cm up (1 cm under a road); bright rail heads, no slit under them; paler sleepers with clips;
  - rail.glb has 8 material slots (was 6).
- #35 corrected: one DSM sample per triangle had hidden E 547430-547500 at +0.17 m. The issue now covers 547430-547550.
- #39 closed: the rail bed and rails are drawn 10 m past the edge and cut exactly on it (7e98821).
  - At E 547900, town-centre and hempstead share every vertex, and the sleepers stay in step (reviewer measured).
- #32 region 7 `hempstead`, E 547900-548750 x N 120700-122000 (8c61772 definition; c33a44d join):
  - 590 buildings; landmarks Manor Primary School, the Hempstead Lane water tower, Bird in Eye Farm Butchers.
  - World walks, every seam gap 0.0: high-street-to-hempstead 1031 m, ringles-cross-to-hempstead 1153 m,
    hospital-to-bird-in-eye 1103 m.
  - The east edge is E 548750 (548700 cut three farm buildings, D40).
  - CI seed refreshed (81.7 MB, seven regions). It went out after the definition, so CI was red until then.
  - add-region now seeds CI first (step 1a).
- #45 closed: trunks keep off every street surface.
  - Before: 24-116 trunks per region stood on pavements.
  - A trunk is now moved clear by its own radius, or dropped if the move would put it into a building (the review
    found one moved into the water tower).
  - Test over every region: no trunk on a street surface, a landmark road or under a roof.
- Reviews:
  - #10: FAIL, then fixed.
  - Region 7, #39, #45: FAIL on the water-tower trunk, then fixed. The rest PASS-WITH-UNVERIFIED.
- Issues opened: #48 (trees doubled on seams), #49 (twisted track), #50 (water sliver and 2 cm step at the
  confluence on E 547900), #51 (rails proud at a level crossing).
- **UNVERIFIED in Unreal** (last Unreal check: 316b726). The unreal lane must rebuild all, including the
  seven-region surround, then check:
  - town-centre `station`:
    - rail file 8/8 slots textured;
    - the footway runs onto the ramp, with no wall at the junction;
    - the coping, its lines and the brick face read as a platform;
    - the rails show as two bright lines from the platform and from the north bank.
  - hempstead:
    - its level opens;
    - walks downsview-crescent 411 m, nevill-road 294 m, bird-in-eye-hill 790 m;
    - the new legs to-hempstead in town-centre, ringles-cross and harlands;
    - the three world walks;
    - screenshots of seam-west-framfield-road, seam-west-hempstead-lane, seam-west-downsview-crescent,
      seam-south-service-road, seam-north-nevill-road, railway (bed and rails carry on across E 547900) and aerial;
    - the three landmarks red;
    - the rail bridge w649704704 and the Hempstead Lane level crossing.
  - Trees in every region (all rebuilt), and every older walk.

## Next
1. #32: Ridgewood south of N 119500 (D33), with the CI seed published before the definition is pushed.
2. #44 (water up to 2 m above its bank: the never-rising fit is likely held up by culverts and road crossings), #40,
   #42, #49, #48, #50, #51; then #43, #35, #36.
3. Close #10 when the unreal lane's `station` screenshot shows the platform reading right.

## Blocked / waiting on user
- None of its own; the owner's walks (STATE.md, Owner asks) cover this lane's seams and streets.
