# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, textures (facades, doors) and the building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- The two D44 reviews' findings are fixed: D48, D49 and D50 (cfa4ecd, dc3d019, be1cbf6). The reviewer failed
  D48/D49 (ledges from wall boxes at the footprint's own edge) and passed D50 with UNVERIFIED in Unreal: the last
  Unreal check (33479c1) ran on 29615e0.

## Done this session (third buildings session, 2026-12-07)
- **D48 (#8): The Highlands' front gables are back.**
  - On the drawn outline the wing search had fitted the two front gables as two hips. The gables stand up from the
    single-storey front and stop at the main ridge: a box that starts inside the footprint, which no hypothesis
    offered.
  - Now a wall the LIDAR shows inside a footprint starts gables, pairs of gables and hips (`wings._wall_boxes`).
  - The search runs once without these boxes and once with them, so no chosen set costs more.
  - The Highlands now fits two gables on all three outlines: OSM's, D44's first, and the one drawn now (rms 0.457).
  - Its test fits the drawn outline and asserts the two front gables.
- **D49: outlines offset with their neighbours are left as OSM draws them.**
  - Verdict `offset`, with `shift_m` in each manifest's `outlines.left`.
  - This undoes the stepped ringles-cross estate (461011479-514).
  - The evidence is posted on #43.
  - A missing `point_classes_2020.tif` is now said for every region, and is an error under `VUCKFIELD_OFFLINE=1`.
  - `roof_report` refuses stale point classes.
  - The add-region skill bins the point cloud before the first build.
- **D50 (the reviewer failed D48/D49):**
  - A wall must stand a wing's width inside the footprint. Before, 85-92 % of D48's walls were the footprint's own
    edge, and the wings from them drew 1 m ledges.
  - Only a would-be redraw becomes `offset`.
  - roof_report on six regions, same outlines: 55 of 5,258 roofs change, 14 better by > 0.05 m, the worst worse by
    0.033 m.
  - Defects: 0 on 3,322 roofs of several wings.
- **Outlines (six regions, plus hempstead):** redrawn 33, offset 14, shared walls 39, rejected 27, not seen 200.
- **Doors that moved > 10 m on redraws** face the same road or a public one. ringles-cross 464200419 and 532763616
  are offsets now (OSM kept).
- **Issues:**
  - opened #52 (offset outlines' roofs are sampled within 1 m, not at their shift);
  - opened #53 (Holy Cross's spike is its spire, LIDAR peak 25.5 m, fitted as a 59° gable; the outline is not at
    fault);
  - opened #55 (the wall guard should be measured along the ridge line: 1-3 small ledges per region);
  - opened #56 for the town lane (hempstead's join worsened town-centre 436448147 and 470803652);
  - commented on #43 (offset evidence; the cases D50 leaves; two corrections to D49's wording);
  - commented on #47 (the forecourt was D24's paving up to OSM's outline, 3-4 m too far north; grass is the honest
    result; open until the next `holy-cross` screenshot).

## Next
1. The unreal lane's check of D48-D50. Views:
   - The Highlands (nursery-lane `highlands-pub`): two front gables, side by side, taller than the main hipped roof.
   - The ringles-cross estate 461011479-514: houses in line along the street, on OSM's outlines.
   - Buckswood Grange (west-park 454735520), Holy Cross (town-centre 420045085) and town-centre 424171404: still
     redrawn.
   - The step pairs D50 leaves: town-centre 623918441/623918442 and west-park 454735516/454735518.
   - Gables that became hips (D50): town-centre 618073229 and 424171408, harlands 442957842, west-park 429376080,
     ringles-cross 874824086; hempstead 464603894 (offset).
2. #41: terrace-aware redraws (keep shared walls), then the rejected ones.
3. #55 (the wall guard measured along the ridge line), #53 (Holy Cross's spire: a pyramid wing for spires), #52 (or wait for #43's per-estate shift). Also #30's
   point-cloud half: drop canopy returns over roofs.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Since D48 its two front wings are gables again: judge it after the next
  Unreal check.
