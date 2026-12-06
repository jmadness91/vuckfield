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
- Reviewer: code PASS; findings fixed. 92 tests, check OK. Python 3.12 + `pipeline/.venv` set up on this PC.

## Next
1. town-centre's other failing criterion: multipolygon-relation buildings (3 missing, 9,012 m^2: Uckfield
   College Main Building r20222542, Grants Hill Court r20222543, school r6211640); `osm.py` reads ways only.
2. Water: the River Uck is a dry grass trench under the new bridge (OSM waterway/natural=water not drawn).
3. Check the tall thin grey building east of the High Street bridge (visible in screenshot `bridge-side`).
4. Remaining M1: complex roofs by LIDAR segmentation, pavements/kerbs.

## Blocked / waiting on user
- **Owner's eye on the screenshots** (`unreal/Saved/Vuckfield/screenshots/`): Claude has checked geometry and
  textures; does it look like Uckfield to someone who lives there? Fly it too (Play) when convenient.
- **Landscape import (UNVERIFIED):** follow README "terrain as a Landscape" for one region; say whether
  step 4's Location already matched `actor_location_cm` (confirms the centring assumption in D12).
- **Roadmap:** adopt the brief's long-term milestones (Mass pedestrians, traffic, town life) into
  `roadmap.md` after M4? And is the Cesium flyover still wanted as a learning step (not done; no Cesium plugin
  on this PC; Cesium for Unreal supports 5.8 from v2.28)?
- (Push: standing permission since 2026-12-06; push after every working step.)

## Known issues (not blocking)
- Repo size: D6 assumed ~3 MB per region; town-centre is 25 MB (terrain.glb 18 MB). Each rebuild adds ~12 MB
  to history. Decide LFS vs heightmap-only terrain before the next big region.
- High Street north end sits 152.9 m from the bbox edge (criterion: 150 m).
- The Highlands' OSM outline includes ~25% non-building; roads ~1 m north of LIDAR (D10); edge buildings
  overhang terrain by up to 5 m (centroid-inside rule).
