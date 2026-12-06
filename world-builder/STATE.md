# Vuckfield state

Last updated: 2026-12-06 (first local session, on the owner's PC)

## Now
- Milestone **M1: looks like Ridgewood** (`world-builder/roadmap.md`). M0 exit test: automated half PASSES; visual half owed.
- Regions: `nursery-lane` (region 1, Ridgewood) and **`town-centre`** (region 2, High Street + station, new).
- The owner's planning brief (2026-10-11) uses a different milestone list (Cesium flyover, Mass people/traffic).
  Reconciling it with `roadmap.md` is waiting on the owner (below).

## Done this session
- **First Unreal runs ever (UE 5.8.4, headless): both regions PASS** placement, scale, orientation, heights
  (worst 0.5 cm / 0.3 cm). Reports: `unreal/Saved/Vuckfield/report_<id>.json` (local, not committed).
- `unreal/Scripts/build_headless.ps1`: one command to build + verify every region in Unreal (D11).
- Region 2 `town-centre`: 1000 x 1300 m, 1981 buildings (1961 LIDAR heights), 481 roads, OSM shift
  (-1.77 E, +1.36 N), 25 MB. Starts at the south end of the High Street looking north.
- Landscape heightmap per region (`heightmap.png`, 16-bit, 1 m) + exact import settings in the manifest (D12).
- `start_view` in region files drives the start camera (was hard-coded to nursery-lane).
- Unreal hygiene: Saved/Intermediate/DDC/Content gitignored; AndroidFileServer disabled (it wrote a token).
- Reviewer: code PASS; findings fixed. 92 tests, check OK. Python 3.12 + `pipeline/.venv` set up on this PC.

## Next
1. Owner's visual check (below), then fix what it shows.
2. town-centre failing acceptance criteria: bridge decks (High Street dips 4.3 m at the River Uck bridge,
   way 403865125: OSM `bridge=yes` + DSM deck height) and multipolygon-relation buildings (3 missing, 9,012 m^2).
3. Remaining M1: complex roofs by LIDAR segmentation, pavements/kerbs.

## Blocked / waiting on user
- **Visual check in the editor** (the automated check cannot judge looks): open `unreal/Vuckfield.uproject`
  (levels are already built), open `L_town_centre` and `L_nursery_lane`, press Play and fly.
  Do textures, roofs and building heights look right? A screenshot or two, plus anything that looks wrong.
- **Landscape import (UNVERIFIED):** follow README "terrain as a Landscape" for one region; say whether
  step 4's Location already matched `actor_location_cm` (confirms the centring assumption in D12).
- **Roadmap:** adopt the brief's long-term milestones (Mass pedestrians, traffic, town life) into
  `roadmap.md` after M4? And is the Cesium flyover still wanted as a learning step (not done; no Cesium plugin
  on this PC; Cesium for Unreal supports 5.8 from v2.28)?
- **Push:** the owner asked to be asked before pushing; this session's commits are local only until then.

## Known issues (not blocking)
- Repo size: D6 assumed ~3 MB per region; town-centre is 25 MB (terrain.glb 18 MB). Each rebuild adds ~12 MB
  to history. Decide LFS vs heightmap-only terrain before the next big region.
- High Street north end sits 152.9 m from the bbox edge (criterion: 150 m).
- The Highlands' OSM outline includes ~25% non-building; roads ~1 m north of LIDAR (D10); edge buildings
  overhang terrain by up to 5 m (centroid-inside rule).
