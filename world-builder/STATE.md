# Vuckfield state

Last updated: 2026-12-08

Shared index (D31). Three lanes build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  8 regions, the rest in the order D33 sets, edges off buildings, D40; a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186), `hempstead` (east of the centre, c33a44d; Unreal PASS on 7a8b4ef),
  `ridgewood` (Ridgewood south of N 119500; Unreal PASS on 4bc4d60) joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
- History before the lanes (2026-12-07): git log and decisions D1-D30.

## Lanes
| Lane | Folder (branch) | Owns | State |
|---|---|---|---|
| `town` | `c:\source\vuckfield-town` (`lane/town`) | Regions, terrain, roads, streets, water, bridges, seams, world join | `lanes/town.md` |
| `buildings` | `c:\source\vuckfield-buildings` (`lane/buildings`) | Building geometry: roofs, facades, doors | `lanes/buildings.md` |
| `unreal` | `c:\source\vuckfield-unreal` (`lane/unreal`) | `unreal/`; runs the Unreal check for every lane | `lanes/unreal.md` |

Rules: touch only your lane file (this file: the milestone line, your own owner asks; the unreal lane the Unreal
check). Rebase on `origin/main` before every push; push with `git push origin HEAD:main`. Set up or re-create a
lane with `world-builder\new_lane.ps1 <lane>`; keep `c:\source\vuckfield`, it holds the shared `data/cache`.

## Unreal check
Updated by the unreal lane after each run of `unreal\Scripts\build_headless.ps1`. Each run says which regions it
re-checked in Unreal and which it carried over, and from which commit.
- Last run: 2026-12-08 14:45-15:20 on c9b74c2 (buildings' #63 D60, one roof material per semi or terrace;
  `-Changed`): **AUTOMATION PASS**.
  - Re-checked all eight regions (every region's buildings changed) and the world: 24 of 24 world viewpoints, 11 of 11
    walks (nothing carried; D57's partial path has still not run). 8 imported, 199 reused.
  - All 11 world walks and both region-level walks PASS, each reaching the same metres as on 1b8bfac (below).
  - Time: 35.0 min (pipeline 5.8, Unreal 29.2; buildings' pytest ran beside its first minutes).
  - From the shots (looks unverified): Trefoil Way 59/61, 19/21 and the big pair one material each; 51-63 High Street
    (shops, left out) unchanged; Framfield Road's odd terrace is clay but slate at its east end (113-117; asked).
  - Pairs: `pairs\semis-63-c9b74c2\`.
- 1b8bfac (town's 51babc8 #40 D58 grading; buildings' 8cfb1da #41 D59): **PASS**, all eight regions, 40.5 min.
  - All 11 world walks PASS (m reached of route):
    - nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands 1499/1507;
    - high-street-to-west-park 946/949, -to-ringles-cross 656/660, -to-hempstead 1026/1031;
    - ringles-cross-to-hempstead 1141/1153, hospital-to-bird-in-eye 1095/1103;
    - highlands-to-hereford-way 1077/1081, nursery-lane-to-village-hall 1366/1377, -to-health-boutique 1348/1359.
  - Region levels: nursery-lane-to-highlands 509/513 and high-street 1013/1016 PASS. Surround: 143,950 triangles.
  - Rocks Road's pavement full width (#40); the #41 row's back one wall. Pairs: `pavements-d58-1b8bfac\`,
    `outlines-41-1b8bfac\`.
- c40c3b4 (town's 0c1cec9 D56 revised; #33; D57; full, the last full check): **PASS**, 36 walks; 50.6 min.
  Pairs: `pairs\rail-d56-0c1cec9\` (ballast shoulders, the crossing, the platform's east part, the deck ends).
- 2db228e (town's D56; #16 landmark red): **PASS**, 35.2 min. Pairs: `pairs\landmark-red-16-2db228e\`.
- 20cd5dd (town's D52/D53 batch, buildings' D54, D55 no fog; full because D55 changed `unreal/`): **PASS**, all
  eight regions, 11 world walks; 52.4 min (Unreal 46.2, slowed by a pytest beside it).
  - #38 closed: no band below the horizon (depth 38.6 -> 0.5 luma). Region levels now show black past their edge
    from the air (#62, left as it is).
  - #40 Rocks Road: no teeth, but the bank covers part of the pavement. #49: level rails on a ~1 m stone wall.
  - Pairs: `pairs\fog-off-d55-20cd5dd\`, `pairs\buildings-d54-20cd5dd\`, `pairs\town-checklist-20cd5dd\`.
- a8ffb03 (#44 water D51): **PASS**, 32.0 min. Pairs: `pairs\water-d51-ca3f304\`.
- Earlier, all PASS (detail: this file at c404b21 and 7883952, and `unreal\Saved\Vuckfield\verified.json`):
  4bc4d60 (ridgewood joined), f427253 (D50), 7a8b4ef (hempstead joined), 33479c1, 29615e0, 316b726, c309a4b,
  27273e0, 5db6a4a, 0958504, 44cd7b0, 253f1a9; 0434a77's first attempt spawned a DefaultPawn (#33).
  - Unchecked, because no viewpoint shows them: Buckswood Grange and town-centre way 424171404 (#18).
- **Main is verified up to c9b74c2** (adc0b93 after it is docs only). Anything pushed after it that changes outputs
  is UNVERIFIED in Unreal until the next check.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new regions, all Unreal PASS: `harlands` (Eastbourne Road to the hospital), `ringles-cross` (London Road to
  the Ringles Cross pub, Manor Park), `hempstead` (Downsview Crescent to the water tower; the railway over the Uck),
  `ridgewood` (The Highlands down Lewes Road to Hereford Way; New Road to the village hall). Do they read as Uckfield?
- Town (D52/D53 batch, Unreal PASS on 2db228e; pairs `...\pairs\town-checklist-20cd5dd\`): #10 the station
  platform; the pub view (#46). Hempstead Lane's low rail 3-4 cm proud of the road, or shape the road to the rails
  (#51, D56)? #64: grade the terrain under the station's track (a 0.54 m hump)? After fa9beba's check (#65, D61):
  paths graded to at most 1:1 (town-centre 547024/121239), or 1:2, which buries 88 m^2 more pavement?
- #8 (buildings): does The Highlands read as the pub now (`...\pairs\buildings-d50-f427253\01`, Unreal PASS)? Point-
  cloud outline (D44); two front gables side by side, stopping at the main ridge (D48, D50).
- Buildings: #41 (D59, Unreal PASS on 1b8bfac): does the Swindells/Topps Tiles row read right trimmed off its yard
  (`...\pairs\outlines-41-1b8bfac\`)? #63 (D60, after its Unreal check): semis and terraces now one roof colour.
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- Unreal (2026-12-08, newest), each with captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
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
