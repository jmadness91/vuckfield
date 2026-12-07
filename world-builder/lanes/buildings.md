# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, textures (facades, doors) and the building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- D44 (outlines from the 2020 point cloud) is pushed (d3425ae + 852fb4b). The reviewer failed the first version;
  its findings are fixed in 852fb4b and the reviewer's re-check of that commit was still running at handoff.
  UNVERIFIED in Unreal.

## Done this session
- #18 closed (owner's choice: pipeline override), extended to every outline (D44):
  - `tools/point_classes.py` (laspy) bins the EA 2020 point cloud into `data/cache/<region>/point_classes_2020.tif`.
    It has 0.5 m cells and 4 bands: building, low (2-4), canopy, unclassified. It ran for all 6 regions, and the CI
    seed was republished (68.8 MB).
  - `vuckfield/outlines.py` checks every outline and `build.py` applies the redraws. The manifest has a new
    `outlines` block: verdicts, `redrawn`, and `left` with a reason for each.
  - `roof_report.py fit --osm` fits on OSM's outlines (before); `cover` is roof cover per building.
- Six regions, 5,412 outlines:
  - 47 redrawn: harlands 1, new-town 2, nursery-lane 3, ringles-cross 15, town-centre 19, west-park 7.
  - Area 10,235 -> 8,301 m^2 (3,249 removed, 1,314 added).
  - Left as OSM draws them: 39 shared walls and 27 rejected (#41). 200 the point cloud does not see (123 of them in
    harlands: the estate was built after 2020).
- roof_report on the redrawn outlines:
  - Roof cover 0.83-0.99 -> 1.00; rms better in every region (town-centre 0.47 -> 0.35 m).
  - 28 better by > 0.1 m, 1 worse: ringles-cross 461011502.
  - Defects 0 on 3,321 roofs of several wings.
- The Highlands (w416462289): 475 -> 544 m^2.
  - The north strip is gone and a south-east wing is added (a flat roof at 3.7 m).
  - The main roof is now hipped and the two front wings fit as hips (D30 had gables).
- The first version (81 redraws) failed review:
  - unclassified returns were counted as ground, so houses were halved;
  - it took in separate blocks;
  - it drew staircases;
  - three outlines stood on service roads.
  All fixed in 852fb4b; there is a lesson in lessons.md.

## Next
1. The reviewer's re-check of 852fb4b: fix what it finds.
2. The unreal lane's check of 852fb4b. Views to look at:
   - The Highlands (nursery-lane `highlands-pub` viewpoint);
   - Buckswood Grange (west-park, w454735520: 2,294 -> 1,407 m^2);
   - Holy Cross church (town-centre, w420045085: 571 -> 471 m^2);
   - town-centre w424171404 (377 -> 415 m^2).
3. #41: terrace-aware redraws (keep shared walls), then the rejected ones. Also #30's point-cloud half: drop
   canopy returns over roofs (the canopy band is in the raster now). Speed: _search's beam.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Its front wings now fit as hips, not D30's gables. Is that right?
