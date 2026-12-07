# Vuckfield state

Last updated: 2026-12-07

Shared index (D31). Three lanes build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  7 regions, the rest in the order D33 sets, edges off buildings, D40; a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186), `hempstead` (east of the centre, c33a44d; unverified in Unreal)
  joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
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
- Last run: 2026-12-07 on 7a8b4ef (main with hempstead joined, c33a44d; tree trunks off every street surface,
  bc1bff4/bf91464, #45; `-Changed`): **AUTOMATION PASS**.
  - Re-checked all seven regions and carried over none: #45 rebuilt every region's trees, and the join changed
    hempstead's neighbours' aprons. 20 imported, 161 reused. The pipeline was not rerun; build/ was already made
    from these inputs.
  - The world: 20 viewpoints PASS, 7 of them new for hempstead (five seams, the railway, the aerial). All 8 world
    walks PASS:
    - nursery-lane-to-london-road 2419/2427 m, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands
      1499/1507;
    - high-street-to-west-park 946/949, high-street-to-ringles-cross 656/660, high-street-to-hempstead 1026/1031;
    - ringles-cross-to-hempstead 1141/1153, hospital-to-bird-in-eye 1095/1103.
  - Walks in region levels: 17 legs were walked only in the world. The other two PASS: nursery-lane-to-highlands
    509/513, high-street 1013/1016.
  - Surround: v3 for all seven regions, 132,122 triangles.
  - Time: 26.4 min (pipeline 0.1, Unreal 26.3), against 30.2 for 33479c1, which also re-checked all seven. The
    one-region case is still not measured.
  - From the shots (looks unverified):
    - hempstead's five seams and the railway carry on into town-centre, harlands and ringles-cross with no step
      visible;
    - trunks that stood on pavements are on the verge (Snatts Road, West Park school, Nursery Lane);
    - the station view is unchanged since 29615e0;
    - rail materials: town-centre 9/9 textured, hempstead 5/5;
    - hempstead's three landmarks are flat red, which renders salmon (#16);
    - a trunk stands in the stream's water beside Hempstead Lane (`hempstead\hempstead-lane-east`).
  - Pairs: `pairs\hempstead-join-7a8b4ef\` (12 jpgs and captions).
- 33479c1 (main with The Highlands' gables back, D48 cfa4ecd, and outlines offset with their neighbours left as OSM
  draws them, D49 dc3d019; `-Changed`, D47): **AUTOMATION PASS**.
  - Re-checked all seven regions, because the buildings lane's code changed every region's buildings.glb. Carried
    over none. Terrain, water and trees were byte-identical, so their imports were reused: 14 imported, 153 reused.
  - The world: every viewpoint, and every walk PASS with the same figures as below.
  - Region walks that are legs of world walks were walked only in the world (11 legs). The rest PASS:
    nursery-lane-to-highlands 509/513 m, high-street 1013/1016, and hempstead's three.
  - Time: 30.2 min (pipeline 6.8, slowed by other lanes' builds; Unreal 23.3), against 37 (4.3 + 32.6) for the full
    check of 29615e0. A one-region change should take about 12 min in Unreal, but that is not measured yet.
  - The Highlands now shows two front gables on the point-cloud outline (third frame of
    `pairs\station-and-outlines-29615e0\02_highlands_before_after.jpg`).
- 29615e0 (main with the #18 outlines 852fb4b, the station platform #10 c42b6ae/61691ae/9b6ec44,
  rail ends #39 7e98821, region 7 hempstead defined, and D47's check itself; `-Rebuild`, full: all re-checked, none
  carried): **AUTOMATION PASS**: all seven regions (hempstead on its own, not yet in the world) and the world PASS.
  The walker is on the road in all eight levels. Every walk passes, the same figures as 316b726's below, plus hempstead
  downsview-crescent 408/410 m, nevill-road 283/294, bird-in-eye-hill 784/789.
  - Time: pipeline 4.3 min (7 regions, 3 at a time), Unreal 32.6. The world level was built in 13 s (76 imports
    reused), against 4.9 min before.
  - Changed views (pairs `unreal\Saved\Vuckfield\pairs\station-and-outlines-29615e0\`): the station's west end
    (#10), The Highlands (hipped front; superseded by cfa4ecd), Holy Cross (outline; its paved forecourt is gone, #47).
    Every other region view is the same as 316b726's.
  - Not in any viewpoint, so unchecked: Buckswood Grange and town-centre way 424171404 (#18).
- 316b726 (ringles-cross joined, surround v3, #28/#37; full): **PASS**, all six regions and the world; every walk
  passes:
  - harlands: eastbourne-road-to-old-common-way 822/835 m, mallard-drive 515/519
  - new-town: ridgewood-to-town 585/590, to-harlands 349/351
  - nursery-lane: to-new-town 634/637, nursery-lane-to-highlands 509/513, to-harlands 530/536
  - ringles-cross: london-road 500/504; west-park: rocks-road 380/382; town-centre: new-town-to-london-road
    1195/1200, high-street 1013/1016, to-west-park 564/566, to-ringles-cross 155/156
  - world: nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands
    1499/1507, high-street-to-west-park 946/949, high-street-to-ringles-cross 656/660
  - Surround: 132,322 triangles. Time: 33 min in Unreal plus 9 min of pipeline.
  - Town's ringles-cross list, from shots (looks unverified): no step at either south seam; Margaret House red
    (salmon, #16), the pub hidden in its viewpoint (#46); aprons on the surround; the River Uck seam unbroken from
    above; Rocks Road's deck capped. Shots: `unreal\Saved\Vuckfield\before-316b726\`, `experiments\checklist-316b726\`.
- Earlier, all PASS: c309a4b (#28/#37, ringles-cross alone), 27273e0 (#20 aprons), 5db6a4a, 0958504, 44cd7b0,
  253f1a9, 0434a77 (that run's first attempt spawned a DefaultPawn, #33).
- Commits after 7a8b4ef that change pipeline or `unreal/` output are unverified in Unreal until the next run, which
  is running now: buildings' D50 (be1cbf6) and region 8 ridgewood, defined but not yet joined (a00d442).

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
