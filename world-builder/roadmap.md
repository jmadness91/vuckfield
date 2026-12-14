# Roadmap

Each milestone has an exit test. A milestone is done when its exit test passes, not when code exists.

## M0: Fly-through of region 1 (current)
Nursery Lane to The Highlands, Ridgewood.
- [x] Pipeline: OSM roads + buildings, EA 1 m LIDAR terrain -> glb
- [x] World-Builder: agents, skills, state, memory, check, CI
- [ ] **Exit test (user, in UE5):** open `unreal/Vuckfield.uproject`, run *Vuckfield > Build level: nursery-lane*,
      press Play, fly from Nursery Lane to The Highlands. Terrain, roads, buildings visible; landmarks red.

## M1: Looks like Ridgewood, not a diagram
- [x] OSM aligned to LIDAR (per-region shift, D9)
- [x] Building heights from LIDAR DSM - DTM (371/373 in region 1)
- [x] Pitched roofs: gabled / gabled-across / hipped / flat fitted to LIDAR; OSM `roof:shape` wins
- [x] Textured materials (brick, render, clay tile, slate, felt, tarmac, paving, grass); seen in UE screenshots
- [ ] Complex roofs (multi-section, e.g. The Highlands): segment footprint by LIDAR before fitting. Built as wings
      fitted to the LIDAR (D27, D28); open until the owner accepts #0008
- [x] Pavements/kerbs alongside residential roads; road junction cleanup (D23, #0007)
- [x] Facades: windows by storey, shopfronts on the street side, front doors (#0009, #0026, D24)
- Terrain as a UE Landscape (heightmap export) so foliage and paint layers work
- Exit test: side-by-side screenshot against Street View at 3 chosen spots is recognisable

## M2: Walkable (exit test passed 2026-12-06, automated)
- [x] Collision on terrain/buildings (D13); first-person character (D16); ground-snapped start
- [x] **Exit test:** walk Nursery Lane to The Highlands at walking pace without falling through or getting stuck.
      `build_headless.ps1 -WalkPace walk`: 508 of 511 m at 1.6 m/s in Play-in-Editor, PASS. The High Street
      (1016 m, over the River Uck bridge) also passes. Still worth the owner's own walk for feel.
      2026-12-06: walk retargeted to Lewes Road in front of the pub (its old end was 45 m away): 509 of 513 m, PASS
      at sprint pace.

## M3: Region 2+ (exit test passed 2026-12-06, automated)
- [x] Regions 2 and 3 via `add-region`; region 3 `new-town` shares a seam with each of the others
- [x] One world level `L_uckfield` with every region at its BNG offset (D20); seam ownership (D21) and one OSM
      shift field with roads cut exactly on the edge (D22); seam tests for terrain, buildings and roads
- [x] **Exit test:** walk across the seam without a visible step. World walk Nursery Lane -> New Town -> High
      Street -> London Road, 2427 m across both seams: legs meet 0.000 m apart in 3D; terrain steps < 1 cm,
      road surface < 6 mm, every road carries on across both seam lines; 2419 m walked in Play-in-Editor, PASS.
      The owner's own walk across a seam is still worth doing (landmark red stops at the seam: #0027).

## M4: Landmarks with authored detail
- Hand-built or photogrammetry model for The Highlands; replace OSM box
- Exit test: user signs off the pub
- The planning brief scopes hand detail to the High Street and the station, from the owner's photos;
  everywhere else keeps the correct layout with generic buildings.

## M5: The whole town
- Every region of Uckfield on World Partition (brief's M3); repo storage decided first (backlog #0011)
- Exit test: walk from Ridgewood to the High Street and the station without a load screen or seam

Vuckfield becomes a zombie survival game in the real Uckfield (D22.1, 2026-12-13). M6 and M7 run beside M5.

## M6: The lived-in look
- The River Uck flows (#156); trees and hedges (#158; Megascans compared, #161); grass near the player (#159);
  parked cars on driveways, at the kerb and in car parks (#157). Art assets may be free UE-only ones (D155.1).
- Exit test: the owner walks nursery-lane, West Park and the High Street bridge and calls them lived in

## M7: Drive
- An unbranded, right-hand-drive car with an interior (D160.1) the player gets into and drives on the left (#160)
- Starts with a fifth lane, `game` (the vehicle, the player, PCG, later the game), set up at the pause before (D108.12)
- Exit test: drive from Ridgewood to the High Street and back

## M8 and on: the game
- Zombies, survival and the first playable slice: designed with the owner (#162), then written here as milestones.
- No traffic or town routines (D22.1 replaces the brief's living town).
- Optional learning step, not a gate: Cesium + Google 3D tiles flyover (brief's M1, backlog #0015).
