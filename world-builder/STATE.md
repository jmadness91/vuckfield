# Vuckfield state

Last updated: 2026-12-07 (owner's PC; streets, front doors, tree crowns)

## Now
- **M1 "looks like Ridgewood"**: pavements, kerbs, junctions (#0007), front doors (#0026) and tree crowns (#0024)
  done; complex roofs (#0008) and the M1 exit test (Street View comparison, #0013, owner) remain. M2, M3 passed.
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
- Region shifts cached on disk (one region builds in ~8 s; `build all` ~40 s). `vuckfield build <id>` warns if the
  world cannot rejoin.
- Reviewer: streets PASS; doors FAIL then PASS after fixes (T-junctions, buried doors, seams, driveways).
- **Last Unreal run (2026-12-07, 5c19f8a): AUTOMATION PASS**, all 3 regions + world; walks pass; crowns on
  M_Foliage without distance fields in every region. 291 tests, check OK, CI green.

## Next
Backlog: `world-builder/backlog/`. Top of it:
1. #0008 complex roofs (The Highlands); #0018 its OSM outline.
2. M5, the whole town: more regions joined via `add-region` step 3a; #0017 void past the world's edge.
3. #0029 soft dark smudges on walls near trees (find the cause with a hide-the-crowns pair in one level).

## Blocked / waiting on user
- **Owner's eye** (only they know Uckfield): press Play, walk north from Nursery Lane through New Town to the
  High Street. Does it read as Uckfield? Any seam visible? Pavements and doors right? Screenshots:
  `unreal/Saved/Vuckfield/screenshots/`. Walking speed, eye height, mouse feel?
- #0024: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #0027 + #0016: keep the red landmark highlights (they stop at seams), or drop them now the town is walkable?
- #0013 Street View comparison at three viewpoints (M1 exit test); #0022 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues
All in the backlog (`labels: priority:p3` for the minor ones). Unreal results are automated; how the world
LOOKS is unverified until the owner has walked it.
