# Vuckfield state

Last updated: 2026-12-06 (first local session, on the owner's PC; automation + screenshots added)

## Now
- **M2 Walkable: exit test passed** (automated, walking pace). M1 "looks like Ridgewood" still open (trees, water,
  facades, pavements). Regions: `nursery-lane` (region 1), `town-centre` (region 2).
- Direction (D15): realistic town first; people/traffic deferred; owner weighing a zombie survival game (#0022).
  Owner's Unreal learning descoped: Claude builds Unreal-side work end to end.

## Done this session
- **First Unreal runs ever (UE 5.8.4, headless): both regions PASS** placement, scale, orientation, heights
  (worst 0.5 cm / 0.3 cm). Reports: `unreal/Saved/Vuckfield/report_<id>.json` (local, not committed).
- `unreal/Scripts/build_headless.ps1`: one command builds + verifies every region in Unreal AND screenshots
  every region viewpoint (`regions/*.json` "viewpoints"); Claude looks at them (D11). Last run: PASS, 12/12.
- Its new checks found and fixed 3 real bugs: Nanite fallback drew 1,046 of the terrain's 650,000 triangles
  (Nanite off, D13); one collision hull over all buildings (complex collision now); Stationary sun stamped
  "Preview" on shadows (Movable now). Textures confirmed imported correctly.
- Region 2 `town-centre`: 1000 x 1300 m, 1981 buildings (1961 LIDAR heights), 481 roads, OSM shift
  (-1.77 E, +1.36 N), 25 MB. Starts at the south end of the High Street looking north.
- Landscape heightmap per region (`heightmap.png`, 16-bit, 1 m) + exact import settings in the manifest (D12).
- `start_view` in region files drives the start camera (was hard-coded to nursery-lane).
- Unreal hygiene: Saved/Intermediate/DDC/Content gitignored; AndroidFileServer disabled (it wrote a token).
- Bridges (`pipeline/vuckfield/bridges.py`): decks run straight between abutments found where LIDAR ground
  and surface agree again; slab underneath. High Street over the Uck: was 4.3 m dip, now level (19.8-20.0 m,
  18.2 m span); acceptance criterion passes (test on the committed glb). 3 bridges in town-centre.
- Multipolygon-relation buildings with courtyards (#0002 closed): town-centre 1984 buildings; region 2
  now meets all its acceptance criteria except the UE fly-through (owner).
- Backlog (D14) and roadmap M5 + deferred human life (D15; owner weighing a zombie survival game, #0022).
- Walking player (#0006 closed, D16): generated BP_Walker + Enhanced Input; spawns on the road; automated
  Play-in-Editor walks pass (Nursery Lane -> Highlands at walking pace; High Street over the bridge).
- Trees (#0005 closed): 698 + 3146 LIDAR trees, instanced in UE (trunks collide, crowns don't); walks still pass.
- Water (#0003 closed): River Uck (with its weir step), streams, a reservoir at LIDAR water level; no collision.
  Auto-exposure clamped (EV100 1-3) after shade under trees washed screenshots out.
- Build outputs no longer committed (#0011, D17): `python -m vuckfield build all` locally; check.py refuses
  tracked `build/`. History purged of old outputs (filter-repo, force-pushed: 22 MB -> 0.24 MB). CI builds all
  regions from the `source-data` release and runs every test (#0025, D19).
- Facades (#0009 closed): windows in whole storeys on every wall, 129 shopfronts; glb images named after
  materials + content-hash imports fixed Interchange re-pointing materials at wrong textures. #0004 explained.
- Reviewer: code PASS; findings fixed. 92 tests, check OK. Python 3.12 + `pipeline/.venv` set up on this PC.

## Next
Backlog: `world-builder/backlog/`. Top of it:
1. A third region joining Ridgewood and the town centre (M3 seam test; start of M5, the whole town).
2. #0007 pavements/kerbs and junctions; #0026 front doors and street-facing shopfronts.
3. #0024 tree crowns; #0008 complex roofs.

## Blocked / waiting on user
- **Owner's eye** (only they know Uckfield): press Play and walk; look at `unreal/Saved/Vuckfield/screenshots/`.
  Does it read as Uckfield? Do walking speed (1.6 m/s, Shift 6 m/s), eye height and mouse feel right?
- #0013 Street View comparison at three viewpoints (M1 exit test); #0022 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues
All in the backlog (`labels: priority:p3` for the minor ones).
