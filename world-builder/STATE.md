# Vuckfield state

Last updated: 2026-12-06 (owner's PC; region 3 joins the world, M3 exit test passed)

## Now
- **M3 Region 2+: exit test passed** (automated). Three regions joined in one level, `L_uckfield` (D20):
  `nursery-lane` (Ridgewood), `new-town` (region 3), `town-centre`. Play starts on Nursery Lane.
- M1 "looks like Ridgewood" still open. Direction (D15): realistic town first; people deferred (#0022).
  Owner's Unreal learning descoped: Claude builds Unreal-side work end to end.

## Done this session
- First Unreal runs (UE 5.8.4, headless, `unreal/Scripts/build_headless.ps1`): every region and the world build,
  verify, screenshot every viewpoint and walk every walk in Play-in-Editor. Fixed on the way: Nanite fallback
  (D13), one collision hull, "Preview" shadows, stale Interchange textures (content-hash imports).
- Region 2 `town-centre`; bridges (#0001), courtyard buildings (#0002), walking player (#0006, D16), trees (#0005),
  water (#0003), facades (#0009). Backlog (D14). Build outputs not committed (D17); CI builds every region from
  the `source-data` release (D19).
- **Region 3 `new-town`** (`regions/new-town.json`): 600 x 550 m, Ridgewood roundabout to Framfield Road, between
  the other two; 600 buildings, 632 trees, St Philip's and the Foresters chapel as landmarks. CI seed refreshed.
- **The joined world** (D20): `world.json` + `python -m vuckfield world` -> `build/world/manifest.json`; Unreal
  `build_world()` places each region at its BNG offset in `L_uckfield` (default map; menu "Build world"), verifies
  each region there, ground under every street viewpoint included.
- **Seams**: a building belongs to the region holding its raw-OSM centroid (D21). The reviewer FAILED the first
  attempt: roads went missing at seams (2 m of New Barn Lane). Fixed (D22): one OSM shift field over the world
  (own shift inside, neighbours' mean on the seam), roads clipped exactly on the edge, walk legs end where their
  road crosses the edge. `tests/test_world.py`: terrain step < 1 cm, no building doubled or dropped, every road
  carries on across both seam lines (step < 6 mm), legs meet within 5 cm in 3D (measured 0.000 m).
- **Last Unreal run: AUTOMATION PASS.** All 3 regions and the world PASS. World walk Nursery Lane -> London Road
  2419 of 2427 m across both seams; M2 walk retargeted to Lewes Road in front of The Highlands (the old target
  was 45 m from the pub): 509 of 513 m (sprint pace). Reviewer re-review: PASS with low findings, all handled.
- 250 tests, check OK, CI green.

## Next
Backlog: `world-builder/backlog/`. Top of it:
1. #0007 pavements/kerbs and junctions (the junction overlap shows at the south seam) and #0026 front doors.
2. #0024 tree crowns; #0008 complex roofs.
3. M5, the whole town: more regions joined via `add-region` step 3a; #0017 void past the world's edge.

## Blocked / waiting on user
- **Owner's eye** (only they know Uckfield): open the project, press Play, walk north from Nursery Lane through
  New Town to the High Street. Does it read as Uckfield? Is a seam visible anywhere? Screenshots:
  `unreal/Saved/Vuckfield/screenshots/` (`world/` for the seams). Walking speed, eye height, mouse feel?
- #0027 + #0016: keep the red landmark highlights (they stop at seams), or drop them now the town is walkable?
- #0013 Street View comparison at three viewpoints (M1 exit test); #0022 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues
All in the backlog (`labels: priority:p3` for the minor ones). Unreal results are automated; how the world
LOOKS is unverified until the owner has walked it.
