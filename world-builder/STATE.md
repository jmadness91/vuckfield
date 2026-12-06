# Vuckfield state

Last updated: 2026-12-06 (first local session, on the owner's PC; automation + screenshots added)

## Now
- Milestone **M1: looks like Ridgewood** (`world-builder/roadmap.md`). M0 exit test: automated half PASSES; visual half owed.
- Regions: `nursery-lane` (region 1, Ridgewood) and **`town-centre`** (region 2, High Street + station, new).
- The owner's planning brief (2026-10-11) uses a different milestone list (Cesium flyover, Mass people/traffic).
  Reconciling it with `roadmap.md` is waiting on the owner (below).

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
- Reviewer: code PASS; findings fixed. 92 tests, check OK. Python 3.12 + `pipeline/.venv` set up on this PC.

## Next
Backlog: `world-builder/backlog/`. Top of it:
1. #0006 walk the town: first-person character + automated walk test (roadmap M2).
2. #0005 trees from LIDAR canopy, #0003 water.
3. #0011 decide repo storage for generated outputs before the next big region.

## Blocked / waiting on user
- **Owner's eye on the screenshots** (`unreal/Saved/Vuckfield/screenshots/`): Claude has checked geometry and
  textures; does it look like Uckfield to someone who lives there? Fly it too (Play) when convenient.
- **Landscape import (UNVERIFIED):** follow README "terrain as a Landscape" for one region; say whether
  step 4's Location already matched `actor_location_cm` (confirms the centring assumption in D12).
- **Roadmap:** adopt the brief's long-term milestones (Mass pedestrians, traffic, town life) into
  `roadmap.md` after M4? And is the Cesium flyover still wanted as a learning step (not done; no Cesium plugin
  on this PC; Cesium for Unreal supports 5.8 from v2.28)?
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues
All in the backlog (`labels: priority:p3` for the minor ones).
