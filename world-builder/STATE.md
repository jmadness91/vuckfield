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
- Last run: 2026-12-07 on 29615e0 (main with the #18 outlines 852fb4b, the station platform #10 c42b6ae/61691ae/9b6ec44,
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
  - ringles-cross: london-road 500/504
  - town-centre: new-town-to-london-road 1195/1200, high-street 1013/1016, to-west-park 564/566, to-ringles-cross
    155/156
  - west-park: rocks-road 380/382
  - world: nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands
    1499/1507, high-street-to-west-park 946/949, high-street-to-ringles-cross 656/660
  - Surround: 132,322 triangles. Time: 33 min in Unreal plus 9 min of pipeline.

  The town lane's ringles-cross list, from screenshots (how it LOOKS is unverified until the owner has seen it):
  - No step at seam-south-london-road or seam-south-browns-lane. The town-centre|ringles-cross seam reads continuous.
  - Margaret House shows red (salmon, #16). The pub's red block is mostly hidden behind a house in its viewpoint (#46).
  - Aprons and edge houses meet the surround without floating: ringles-cross N 122000 at E 547900-548350, and
    nursery-lane's west edge.
  - From above, the River Uck crosses the west-park seam without a visible break (tree crowns block a low view).
  - Rocks Road's deck ends in a capped slab on the west edge.
  - Every other region's screenshots are unchanged from c309a4b (mean difference 0.2 of 255).
  - Shots: `unreal\Saved\Vuckfield\before-316b726\`, `experiments\checklist-316b726\`, `experiments\uck-seam-316b726\`.
    The owner's pairs are in `pairs\ringles-cross-join\`.
- Earlier, all PASS: c309a4b (#28/#37, ringles-cross alone), 27273e0 (#20 aprons), 5db6a4a, 0958504, 44cd7b0,
  253f1a9, 0434a77 (that run's first attempt spawned a DefaultPawn, #33).
- Commits after 316b726 that change pipeline or `unreal/` output are unverified in Unreal until the next run.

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
- #8 (buildings): does The Highlands read as the pub now? Since D44 (852fb4b) its outline comes from the point cloud
  (north garden strip gone, south-east wing added) and its two front wings fit as hips, not gables: right or wrong?
  Judge after the next Unreal check.
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #27 + #16: keep the red landmark highlights (they stop at seams, render salmon), or drop them?
- Unreal (2026-12-07): `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\ringles-cross-join\` (4 jpgs,
  captions.txt): do the seams to Ringles Cross and the world's edge south of it read right? And
  `...\pairs\owner-2026-12-07\`: do walls
  in tree shade read right now (#29, 09), and does the land past the world's edge read as countryside from the air
  (#17, 05)? A thin haze band is left at the horizon (#38).
- #13 Street View comparison at three viewpoints (M1 exit test); #22 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; every lane pushes after each working step.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
