# Lane: buildings

Last updated: 2026-12-08
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, textures (facades, doors) and the building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Session 4 paused by the owner after #59 (D54). **D54 is UNVERIFIED in Unreal**: the last Unreal check (f427253)
  ran before it. It changes buildings.glb in ridgewood, new-town and nursery-lane only.
- #41 is half built, not on main: branch `wip/buildings-41` on origin (09c2a36, based on 539094a; outlines.py and
  test_outlines.py only). Rebase it on main to resume.

## Done this session (fourth buildings session, 2026-12-08)
- **#59, D54 (ridgewood's new estate, newer than the survey):**
  - A house tagged over 3 storeys that the LIDAR does not see takes its kind's default. w1495918020 (8 levels) was
    24.8 m tall and is now 5.0 m to the eave.
  - Three 2020 shells (59 and 61 Trefoil Way, 24 Red Clover Road) take the default pitched roof.
  - A clay reading the colour of the open ground round the outline is dropped. Photo colours: ridgewood 41 -> 3,
    new-town 411 -> 407, nursery-lane 8 -> 6.
  - The reviewer failed the first version (the flight's edge; total height); both are fixed, and the re-review is
    PASS-WITH-UNVERIFIED (#59 stays open for the shells the point cloud sees).
  - roof_report on ridgewood: rms 0.300 -> 0.300, defects 0.
- **D50 "flat box" in the unreal lane's new-town seam-north pair is #61:**
  - The building is new-town w424502977.
  - D48's version had a 0.97 m ledge.
  - D50's version has a lean-to running on under the hip, which hides the hip from the street.
  - The same pattern is in 81 roofs town-wide.
  - A fix in `_compatible` was tried and reverted: it cost w449581729 its wings.
  - Measured D48 -> D50 on every region: complex roofs fell (town-centre 704 -> 559), and 248 roofs are worse by
    > 0.1 m. These are mostly D48's ledges, which made the rms look better.
- **#41, terrace-aware redraw (branch `wip/buildings-41`, not on main):**
  - Touching outlines are judged as one union (`outlines._group`), and the union is offset, redrawn or left.
  - A redrawn union is cut back into its members. Shared walls stay exactly OSM's. Parts narrower than 1 m are
    ignored, and added parts are cut along the shared wall's line.
  - Results: shared walls 39 -> about 23. Swindells, J&S, Topps Tiles and Howdens are trimmed together. Reasons are
    in the manifest (`why: group: ...`).
  - Synthetic and real-data tests are written.
  - Not yet run: roof_report, the ledge check, contact sheets of the final version, a reviewer pass.
- Issues: opened #61; commented on #41 and #59.

## Next
1. The unreal lane's check of D54:
   - ridgewood `hereford-way`: no tower;
   - Trefoil Way: 59 and 61 pitched;
   - the estate's roofs in the 45/55 mix.
2. #41:
   - check out `wip/buildings-41` and rebase it on main;
   - roof_report fit/compare/defects;
   - ledges (`rv49\ledgelib.py`);
   - contact sheets (`b4\zoom2.py`);
   - reviewer, then push.
3. #61 with #55 (wall boxes), #52, #53.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
