# Vuckfield state

Last updated: 2026-12-07 (owner's PC; streets, front doors, tree crowns, complex roofs)

## Now
- **M1 "looks like Ridgewood"**: pavements, kerbs, junctions (#0007), front doors (#0026), tree crowns (#0024) and
  complex roofs (#0008, built; owner to accept) done; the M1 exit test (Street View comparison, #0013, owner) remains.
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre` joined in `L_uckfield` (D20). Play starts on
  Nursery Lane. Direction (D15): realistic town first; people deferred (#0022). Claude builds Unreal-side work.

## Done this session
- First Unreal runs (UE 5.8.4, headless `unreal/Scripts/build_headless.ps1`): build, verify, screenshot and walk
  every region and the world. Region 2 and 3, bridges, trees, water, facades, walking player, CI from the
  source-data seed (D19), joined world and seams (D20-D22): see git log and decisions.
- **Streets (#0007, D23)**: `pipeline/vuckfield/streets.py`. One merged carriageway (junction corners rounded to a
  4 m kerb radius), 2 m pavements by class and OSM sidewalk tags (none on service roads, the A22 trunk, a side
  with a mapped sidewalk, or a roundabout's island), 12 cm kerb, paths in the same paved surface, pavements up to
  shop fronts and main-road frontages. Surfaces lie on the terrain's own triangles (+3 cm / +15 cm); bridge spans
  stay deck ribbons; slivers removed (Unreal dropped them). Still continuous across both seams (tests).
- **Front doors (#0026, D24)**: door tiles in 4 colours; on the front wall of 367/368, 593/596, 1838/1842 houses
  (public road first, then service road, path, nearest road); storeys count from the street; no corner
  T-junctions; shopfronts only on street-facing walls.
- **Tree crowns (#0024, D25, D26)**: cut-out leaf / needle cards on a generated Two Sided Foliage material
  (`M_Foliage`, built by the importer), crowns' distance-field lighting off, sky light 2.0; conifers (15-22 %) are
  crowns the leaf-off LIDAR cannot see through; thinner trunks with limbs. Under-crown near-black pixels 72-96 %
  -> 3-65 % (median luminance 2-6 -> 19-45). Found by a lighting experiment in one level (lesson 2026-12-07).
- **Complex roofs (#0008, D27, D28)**: `pipeline/vuckfield/wings.py`. A roof no single shape fits (untrimmed rms
  > 0.2 m) is several wings (gabled, hipped, flat, lean-to over rectangles of the footprint) chosen by beam search
  against the LIDAR; the highest wing wins, so cross gables meet in valleys and extensions meet the wall above them.
  107 / 204 / 796 complex buildings; lean-to is a new single shape. Geometry: one face network in the wings' frame;
  on every complex building no wall drawn twice, no crack, no wall fin, no tile on end. Doors 367 / 593 / 1837.
  The Highlands: hipped main range + front cross gable (photos: Wikimedia Commons, Category:Highlands Inn, Uckfield).
- Better data found (#0030): EA point cloud 2020 (LAZ) and 10 cm aerial photos 2009 (ECW) for both Uckfield tiles,
  downloaded to `data/cache/survey/`; unread until `laspy[lazrs]` / an ECW-capable GDAL are installed (owner).
- Region shifts cached on disk (one region builds in ~8 s; `build all` ~95 s with roof wings). `vuckfield build
  <id>` warns if the world cannot rejoin.
- Reviewer: streets PASS; doors FAIL then PASS; complex roofs FAIL (walls x3 on real outlines, shopfronts, doors) then
  PASS, then should-fixes done (fins, tiles on end, lean-to rules).
- **Last Unreal run (2026-12-07, 79c871e): AUTOMATION PASS**, all 3 regions + world; walks pass. 321 tests,
  check OK. How the new roofs LOOK is unverified until the owner walks it.

## Next
Backlog: `world-builder/backlog/`. Top of it:
1. M5, the whole town: more regions joined via `add-region` step 3a; #0017 void past the world's edge.
2. #0030 roofs from the point cloud and aerial photos (once the readers are installed); #0031 off-centre gables.
3. #0029 soft dark smudges on walls near trees (find the cause with a hide-the-crowns pair in one level).

## Blocked / waiting on user
- **Owner's eye** (only they know Uckfield): press Play, walk north from Nursery Lane through New Town to the
  High Street. Does it read as Uckfield? Any seam visible? Pavements and doors right? Screenshots:
  `unreal/Saved/Vuckfield/screenshots/`. Walking speed, eye height, mouse feel?
- #0008: accept "wings chosen by their fit to the LIDAR" for its "split by roof planes" (D27), and judge The
  Highlands' roof (hipped range + one front gable; no dormers) against the pub. Then it can close.
- #0030: may Claude `pip install "laspy[lazrs]"` into `pipeline/.venv` (reads the EA point cloud)? Install QGIS
  (or OSGeo4W GDAL with ECW) to read the 10 cm aerial photos?
- #0024: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #0027 + #0016: keep the red landmark highlights (they stop at seams), or drop them now the town is walkable?
- #0013 Street View comparison at three viewpoints (M1 exit test); #0022 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues
All in the backlog (`labels: priority:p3` for the minor ones). Unreal results are automated; how the world
LOOKS is unverified until the owner has walked it.
