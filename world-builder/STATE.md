# Vuckfield state

Last updated: 2026-12-07

Shared index (D31). Three lanes build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  6 regions, the rest in the order D33 sets, edges off buildings, D40).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186; unverified in Unreal) joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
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
- Last run: 2026-12-07 on c309a4b (main: bridges and rivers across seams #28/#37 61de910 + 472ab1d, region 6
  `ringles-cross` defined, surround v3; `-Rebuild`): **AUTOMATION PASS**: all six regions (ringles-cross on its own,
  not yet in the world: london-road walk 500/504 m) and the world PASS; every walk passes, figures as below.
- 27273e0 (main 1d7e7d2: #20 aprons and their review fixes, #31 review fixes 72ebe0a; with
  the surround kept under the aprons; pipeline rebuilt from 27273e0 just before, `c:\source\vuckfield-unreal`):
  **AUTOMATION PASS**: harlands, new-town, nursery-lane, town-centre, west-park and world all PASS; walker on the
  road in all six; every walk passes: harlands eastbourne-road-to-old-common-way 822/835 m, mallard-drive 515/519;
  new-town ridgewood-to-town 585/590, to-harlands 349/351; nursery-lane to-new-town 634/637, to-highlands 509/513,
  to-harlands 530/536; town-centre new-town-to-london-road 1195/1200, high-street 1013/1016, to-west-park 564/566;
  west-park rocks-road 380/382; world nursery-lane-to-london-road 2419/2427, nursery-lane-to-harlands 1353/1371,
  roundabout-to-harlands 1499/1507, high-street-to-west-park 946/949. Rail file 6/6 slots textured, 13,212
  triangles; surround placed (115,222 triangles). Screenshots: `unreal/Saved/Vuckfield/screenshots/` there; the
  owner's set: `unreal\Saved\Vuckfield\pairs\owner-2026-12-07\`.
- Earlier the same day, all PASS: 5db6a4a (west-park water, ac73783), 0958504 (railway, photo roofs, #31, #34,
  west-park, #29 fix, surround v2), 44cd7b0, 253f1a9 (harlands), 0434a77 (second run; the first, in the fresh folder,
  spawned a DefaultPawn, #33).
- Commits after c309a4b that change pipeline or `unreal/` output are unverified in Unreal until the next run.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new region `harlands` (D33): from Nursery Lane walk east along Eastbourne Road, or from the roundabout along
  Mallard Drive, into the estate to the hospital. Does it read as Harlands? (Unreal check passed on 253f1a9.)
- Town: new region `ringles-cross` (after the next Unreal check): from the top of the High Street walk north up
  London Road to the Ringles Cross pub, then into Manor Park. Does it read as north Uckfield?
- #8 (buildings): does The Highlands read as the pub now (two front gables; screenshot pair sent 2026-12-07)?
- #18 (buildings): The Highlands' OSM outline is 38 % not building and misses a wing (point cloud). Edit OSM, or let
  the pipeline draw it from the point cloud?
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- #27 + #16: keep the red landmark highlights (they stop at seams, render salmon), or drop them?
- Unreal (2026-12-07): look at `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\owner-2026-12-07\`: do walls
  in tree shade read right now (#29, 09), and does the land past the world's edge read as countryside from the air
  (#17, 05)? A thin haze band is left at the horizon (#38).
- #13 Street View comparison at three viewpoints (M1 exit test); #22 what Vuckfield becomes.
- (Push: standing permission since 2026-12-06; every lane pushes after each working step.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
