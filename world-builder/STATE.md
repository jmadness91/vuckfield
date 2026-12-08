# Vuckfield state

Last updated: 2026-12-07

Shared index (D31). Three lanes build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  8 regions, the rest in the order D33 sets, edges off buildings, D40; a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186), `hempstead` (east of the centre, c33a44d; Unreal PASS on 7a8b4ef),
  `ridgewood` (Ridgewood south of N 119500; unverified in Unreal) joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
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
- Last run: 2026-12-08 on 4bc4d60 (ridgewood joined to the world; `-Changed`, the first partial run): **AUTOMATION
  PASS**.
  - Re-checked harlands, nursery-lane and ridgewood (their outputs changed) and the world. Carried over hempstead,
    new-town, ringles-cross, town-centre and west-park, as verified on 54c825b. 11 imported, 130 reused.
  - World: 26 viewpoints. All 11 world walks PASS (m reached of route):
    - nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands 1499/1507;
    - high-street-to-west-park 946/949, -to-ringles-cross 656/660, -to-hempstead 1026/1031;
    - ringles-cross-to-hempstead 1141/1153, hospital-to-bird-in-eye 1095/1103;
    - nursery-lane-to-hereford-way 903/912, -to-village-hall 1366/1377, -to-health-boutique 1348/1359.
  - Region level: nursery-lane-to-highlands 509/513. 11 legs were walked only in the world.
  - Surround: v3 for all eight regions, 143,950 triangles.
  - Time: 28.3 min (pipeline 5.6, which rebuilds all 8 when regions/ changes; Unreal 22.7). The world level is most
    of it: 26 shots and 11 walks, about 17 min whatever is carried over.
  - From the shots (looks unverified): ridgewood's three north seams carry on with no step visible. Pairs:
    `pairs\ridgewood-join-4bc4d60\`.
- f427253 (buildings' D50; ridgewood alone; recorded as 54c825b, the same tree before a rebase): **PASS**.
  - Re-checked all eight regions; 33.8 min (pipeline 5.7, Unreal 28.1).
  - Shots:
    - The Highlands and Holy Cross are unchanged since 33479c1;
    - a white building at new-town's north seam (w449581729 or w424502977) lost its hipped roof.
  - Pairs: `pairs\buildings-d50-f427253\`.
- 7a8b4ef (hempstead joined; trunks off streets, #45): **PASS**, all seven re-checked, 26.4 min. Pairs:
  `pairs\hempstead-join-7a8b4ef\`.
- Earlier, all PASS (detail: this file at c404b21, and `unreal\Saved\Vuckfield\verified.json`):
  - `-Changed` runs: 33479c1 (D48/D49, all seven, 30.2 min);
  - full runs: 29615e0 (#18 outlines, the platform #10, D47; 36.9 min), 316b726 (ringles-cross joined), c309a4b,
    27273e0, 5db6a4a, 0958504, 44cd7b0, 253f1a9;
  - 0434a77: that run's first attempt spawned a DefaultPawn (#33).
  - Unchecked, because no viewpoint shows them: Buckswood Grange and town-centre way 424171404 (#18).
- Commits after 4bc4d60 that change output are unverified in Unreal until the next run: the ridgewood review
  fix (0af848c); town's #44 water fix is due next, and one check will cover both.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new region `harlands` (D33): from Nursery Lane walk east along Eastbourne Road, or from the roundabout along
  Mallard Drive, into the estate to the hospital. Does it read as Harlands? (Unreal check passed on 253f1a9.)
- Town: new region `ringles-cross` (Unreal check PASS on 316b726): from the top of the High Street walk north up
  London Road to the Ringles Cross pub, then into Manor Park. Does it read as north Uckfield?
- Town: new region `hempstead` (after the next Unreal check): from the top of the High Street walk east along
  Downsview Crescent past Manor Primary School to the Hempstead Lane water tower; or from the hospital up to Bird
  in Eye Hill. Does it read as east Uckfield? And the railway out of the station across the River Uck.
- Town: #10 the station platform (after the next Unreal check): from the High Street footway, does it read as
  Uckfield's platform now (ramp at the footway, coping and tactile strip, brick face, rails showing)?
- #8 (buildings): does The Highlands read as the pub now? Its outline comes from the point cloud (D44: north garden
  strip gone, south-east wing added), and since D48/D50 its two front wings are gables again, side by side and stopping
  at the main ridge. Judge after the next Unreal check of D48-D50.
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #27 + #16: keep the red landmark highlights (they stop at seams, render salmon), or drop them?
- Unreal (2026-12-07, newest): `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\hempstead-join-7a8b4ef\`
  (12 jpgs and captions.txt):
  - Do hempstead's five seams and the railway read as one town (01-06, 12)?
  - Do the trunks moved off the pavements look right (08-10)?
  - The flat green past the world's edge (07) is #54: woods, fields or aerial imagery?
  - Also `...\pairs\ridgewood-join-4bc4d60\` (ridgewood's seams) and `...\pairs\buildings-d50-f427253\` (The
    Highlands, Holy Cross and D50's roofs).
- Unreal (2026-12-07): `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\station-and-outlines-29615e0\`
  (station west end #10; The Highlands in three steps #8/#18/D48; Holy Cross #18, #47): do they read right?
  And `...\pairs\ringles-cross-join\` (4 jpgs,
  captions.txt): do the seams to Ringles Cross and the world's edge south of it read right? And
  `...\pairs\owner-2026-12-07\`: do walls
  in tree shade read right now (#29, 09), and does the land past the world's edge read as countryside from the air
  (#17, 05)? A thin haze band is left at the horizon (#38).
- #13 Street View comparison at three viewpoints (M1 exit test); #22 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; every lane pushes after each working step.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
