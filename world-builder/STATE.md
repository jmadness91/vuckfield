# Vuckfield state

Last updated: 2026-12-08

Shared index (D31). Four lanes (D70) build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  9 regions, the rest in the order D33 sets, edges off buildings, D40; a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186), `hempstead` (east of the centre, c33a44d; Unreal PASS on 7a8b4ef),
  `ridgewood` (Ridgewood south of N 119500; Unreal PASS on 4bc4d60), `new-barn-lane` (Ridgewood west of Lewes Road,
  bfc138a; Unreal PASS on bfc138a) joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
- History before the lanes (2026-12-07): git log and decisions D1-D30.

## Lanes
| Lane | Folder (branch) | Owns | State |
|---|---|---|---|
| `town` | `c:\source\vuckfield-town` (`lane/town`) | Regions, terrain, roads, streets, water, bridges, seams, world join | `lanes/town.md` |
| `buildings` | `c:\source\vuckfield-buildings` (`lane/buildings`) | Building geometry: roofs, facades, doors | `lanes/buildings.md` |
| `unreal` | `c:\source\vuckfield-unreal` (`lane/unreal`) | `unreal/`; runs the Unreal check for every lane | `lanes/unreal.md` |
| `textures` | `c:\source\vuckfield-textures` (`lane/textures`) | Surface textures and which surface gets which (D70) | `lanes/textures.md` |

Rules: touch only your lane file (this file: the milestone line, your own owner asks; the unreal lane the Unreal
check). Rebase on `origin/main` before every push; push with `git push origin HEAD:main`. Set up or re-create a
lane with `world-builder\new_lane.ps1 <lane>`; keep `c:\source\vuckfield`, it holds the shared `data/cache`.

## Unreal check
Updated by the unreal lane after each run of `unreal\Scripts\build_headless.ps1`. Each run says which regions it
re-checked in Unreal and which it carried over, and from which commit.
- Last run: 2026-12-08 20:09-20:48 on bfc138a (town's cab9b80 and bfc138a: new-barn-lane joined to the world, #32;
  `-Changed`): **AUTOMATION PASS**. Re-checked new-barn-lane, new-town, nursery-lane, ridgewood; carried harlands,
  hempstead, ringles-cross, town-centre, west-park (as on f13abb8). World all 30 viewpoints and 14 walks: the 11 old as
  on 1b8bfac, the new highlands-to-farm-drive 756/760, hereford-way-to-pasture-place 798/816,
  shepherds-way-to-new-barn-lane 231/239. 16 imported, 146 reused. 38.9 min (pipeline 12.2, Unreal 26.7).
  Pairs `new-barn-lane-join-bfc138a\` (12). Befores for #72/#74, #73 and #76: `experiments\before-72-73-74-76-bfc138a\`.
- f13abb8 (buildings' #71 D67, #69 D69; new-barn-lane in its own level): **PASS**, all 9 re-checked, world all;
  new-barn-lane's walks farm-drive 324/326, wheatsheaf-avenue 238/245, from-new-town 118/125 m; 39.6 min (pipeline
  7.1, Unreal 32.5; recorded by hand: the script's parent died at 19:50). Pairs `roofs-71-69-f13abb8\`.
- ba08aa9 (town's b95fe0b, #19 step (b), D66): **PASS**, all 8, world all (nursery-lane-to-harlands passes #73's 0.89
  m drop); 42.4 min. Pairs `roads-19-b95fe0b\`. 5956fe6 (c16837d: #55, #52, #53): **PASS**, 7 re-checked; 38.7 min.
- b5f391e (#61 D62): **PASS**, D57's first partial run (2 regions re-checked, 6 carried; world 21 of 24 viewpoints, 6
  of 11 walks; carried PNGs byte-identical; still unverified: the world spawn check when no walk is due). bf47b2e
  (#65): **PASS**, all eight, 41.8 min. c9b74c2 (#63): **PASS**, all eight, 35.0 min.
- 1b8bfac (town's D58; buildings' D59): **PASS**, all eight, 40.5 min. World walks (m reached of route; the same on
  every check since): nursery-lane-to-london-road 2419/2427, -to-harlands 1353/1371, roundabout-to-harlands 1499/1507,
  high-street-to-west-park 946/949, -to-ringles-cross 656/660, -to-hempstead 1026/1031, ringles-cross-to-hempstead
  1141/1153, hospital-to-bird-in-eye 1095/1103, highlands-to-hereford-way 1077/1081, nursery-lane-to-village-hall
  1366/1377, -to-health-boutique 1348/1359. Region levels: nursery-lane-to-highlands 509/513, high-street 1013/1016.
- c40c3b4 (D56 revised; #33; D57; full, the last full check): **PASS**, 36 walks, 50.6 min. 20cd5dd (full; D52-D55,
  no fog): **PASS**, 52.4 min; region levels black past their edge from the air (#62).
- Earlier, all PASS (detail: this file at c404b21 and 7883952, and `unreal\Saved\Vuckfield\verified.json`):
  2db228e, a8ffb03, 4bc4d60 (ridgewood joined), f427253 (D50), 7a8b4ef (hempstead joined), 33479c1, 29615e0,
  316b726, c309a4b, 27273e0, 5db6a4a, 0958504, 44cd7b0, 253f1a9; 0434a77's first attempt spawned a DefaultPawn (#33).
  - Unchecked, because no viewpoint shows them: Buckswood Grange and town-centre way 424171404 (#18).
- **Main is verified up to bfc138a** (new-barn-lane joined). Anything pushed after it that changes outputs is
  UNVERIFIED in Unreal until the next check.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new regions, all Unreal PASS: `harlands` (Eastbourne Road to the hospital), `ringles-cross` (London Road to
  the Ringles Cross pub, Manor Park), `hempstead` (Downsview Crescent to the water tower; the railway over the Uck),
  `ridgewood` (The Highlands down Lewes Road to Hereford Way; New Road to the village hall). Do they read as Uckfield?
  New, UNVERIFIED in Unreal: `new-barn-lane` (New Barn Lane, Sand Ridge, the farm drive, Wheatsheaf Avenue).
- Town (D52/D53 batch, Unreal PASS on 2db228e; pairs `...\pairs\town-checklist-20cd5dd\`): #10 the station
  platform; the pub view (#46). Answered 2026-12-08, now in the town lane's queue: paths stay at 1:1 (#65);
  raise Hempstead Lane to the rails (#51); level the station track's ground (#64); raise the ground against a
  house front (#73). #19 (D66): Unreal PASS on ba08aa9, pairs `roads-19-b95fe0b\` (judged on #19, #73).
- #8 (buildings): does The Highlands read as the pub now (`...\pairs\buildings-d50-f427253\01`, Unreal PASS)? Point-
  cloud outline (D44); two front gables side by side, stopping at the main ridge (D48, D50).
- Buildings (Unreal PASS, looks yours): #41 the Swindells row; #63 semis one colour; #61 52 New Town's hip; #55 fewer
  ledges, #52 offset outlines' roofs, #53 Holy Cross's spire (`roofs-55-52-53-c16837d\`). Awaiting their check: #71
  (tagged ridges turned, D67), #69 (seam semis one material, D69); #70 closed as the LIDAR's step (D68).
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- Unreal (2026-12-08, newest), each with captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
  - `new-barn-lane-join-bfc138a\` (the join: Brome Grove's seam bank, 3 Shepherds Way's ledge, 30 Red Clover Road);
  - `roofs-71-69-f13abb8\` (#71 tagged ridges turned, Lion Mews 1, 4, 7 keep their gables; #69 seam semis one material);
  - `roads-19-b95fe0b\` (#19 D66: streets levelled across; 11-17 the three spots D66 makes worse, #73);
  - `roofs-55-52-53-c16837d\` (#55 ledges gone, #52 offset roofs, #53 Holy Cross's spire; 01: the garages' tall slope?);
  - `roofs-61-b5f391e\` (#61) and `grading-d61-fa9beba\` (#65: 01 is the footway to judge 1:1 against 1:2 by);
  - `semis-63-c9b74c2\` (#63): semis and terraces one roof material (Trefoil Way, Framfield Road); shops unchanged.
  - `pavements-d58-1b8bfac\` (#40 Rocks Road, Snatts Road, flat streets) and `outlines-41-1b8bfac\` (the Swindells
    row): do they read right? `rail-d56-0c1cec9\`: the shoulders, the crossing, the platform's east end (raised).
  - `fog-off-d55-20cd5dd\`: no fog (#38); is region levels' black past the edge (08, #62) fine as it is?
  - `buildings-d54-20cd5dd\`: the Hereford Way tower gone; Trefoil Way (half-slate semis: fixed, #63).
  - `town-checklist-20cd5dd\`: Rocks Road (#40), the rails (#49), the crossing, the pub's front (#46), the Uck seams.
- Unreal (2026-12-07): `...\pairs\hempstead-join-7a8b4ef\` (seams; trunks off pavements; the flat green past the
  edge, #54: woods, fields or aerial imagery?); `ridgewood-join-4bc4d60\`; `buildings-d50-f427253\`;
  `station-and-outlines-29615e0\`; `ringles-cross-join\`; `owner-2026-12-07\` (walls in tree shade #29, 09; the
  land past the edge from the air #17, 05).
- #13 Street View comparison at three viewpoints (M1 exit test); #22 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; every lane pushes after each working step.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
