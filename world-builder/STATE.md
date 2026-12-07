# Vuckfield state

Last updated: 2026-12-07

Shared index (D31). Three lanes build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  5 regions, the rest in the order D33 sets, edges off buildings, D40).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park` joined in
  `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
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
Updated by the unreal lane after each run of `unreal\Scripts\build_headless.ps1 -Rebuild`.
- Last run: 2026-12-07 on 5db6a4a (main e804b25: west-park review fixes ac73783, water and bridges; `-Rebuild`):
  **AUTOMATION PASS**: harlands, new-town, nursery-lane, town-centre, west-park and world all PASS; walker on the
  road in all six; every walk passes (west-park rocks-road 380/382 m, town-centre to-west-park 564/566, world
  high-street-to-west-park 946/949, the others as below); town-centre's rail file imports, 6 of 6 material slots
  textured, 13,212 triangles; surround placed (115,222 triangles). Not yet checked: 4c4184c (#20 aprons), 72ebe0a.
- Before: 0958504 (main 5c65a2b: railway #10, photo roofs #30, #31, #34, west-park; #29 fix, surround v2): PASS.
- Before: 2026-12-07 on 253f1a9 (main with harlands, 224d5a1; pipeline rebuilt; `c:\source\vuckfield-unreal`):
  **AUTOMATION PASS**: harlands, new-town, nursery-lane, town-centre and world all PASS; the walker spawns on the
  road in all five; every walk passes: harlands eastbourne-road-to-old-common-way 822/835 m, mallard-drive 515/519 m;
  new-town ridgewood-to-town 585/590, to-harlands 349/351; nursery-lane to-new-town 634/637, to-highlands 509/513,
  to-harlands 530/536; town-centre new-town-to-london-road 1195/1200, high-street 1013/1016; world
  nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371, roundabout-to-harlands 1499/1507.
  Screenshots: `unreal/Saved/Vuckfield/screenshots/` there. 0434a77 also passed (second run; the first run in the
  fresh folder spawned a DefaultPawn, #33, and then could not load the next level; that cascade is fixed).
- Commits after 2c6c6a2 that change pipeline or `unreal/` output are unverified in Unreal until the next run.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new region `harlands` (D33): from Nursery Lane walk east along Eastbourne Road, or from the roundabout along
  Mallard Drive, into the estate to the hospital. Does it read as Harlands? (Unreal check passed on 253f1a9.)
- #8 (buildings): does The Highlands read as the pub now (two front gables; screenshot pair sent 2026-12-07)?
- #18 (buildings): The Highlands' OSM outline is 38 % not building and misses a wing (point cloud). Edit OSM, or let
  the pipeline draw it from the point cloud?
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #27 + #16: keep the red landmark highlights (they stop at seams, render salmon), or drop them?
- #13 Street View comparison at three viewpoints (M1 exit test); #22 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; every lane pushes after each working step.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
