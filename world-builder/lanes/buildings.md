# Lane: buildings

Last updated: 2026-12-10
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 16 handed off after pushing #131 (D131.1) as 1421cc6, **UNVERIFIED in Unreal** (cameras
  `world-builder/cameras/131-walled-doors.json`). #131 stays open: the owner's call on 437671717 (owner-ask).

## Done this session (sixteenth buildings session, 2026-12-10)
- **#131, D131.1 (1421cc6, review fixes 47aef67, lessons 375af50):** a walled front door takes a free bay of
  its own wall (`meshes._other_bays`, each bay tested where its door would stand before drawing), unless #91's next
  wall faces its street better (`_facing_rank`, front_door's ranking). Manifest count `front_doors_rebayed`.
  - Of 329 doors #91 moves, 2 had a free bay on their wall. town-centre 420045089 takes it: door and flight back on
    the east wall, floor 2.78 m lower, blank ground-floor walls 140 -> 138 (#105's pair 09). 437671717 keeps #91's
    wall (a path 4.6 m off, in the row of doors, against 23.3 m from a stagger's end).
  - The other 327: every bay walled (326 with no free 1 m at all). Nothing else moves; time unchanged.
  - Review PASS-WITH-NOTES (only 420045089 changes, triangle by triangle; no free bay missed in 330 walled doors);
    notes fixed. Tests: 9 functions, 23 cases with #91's; mutants 31/31 killed. Blender pairs
    `previews\b131\final\pairs\` (as pushed; `after\` holds the rejected 437671717).
  - Slowed: 20 min on a 40 s "cost" that was photos off in the archive copy; 30 min on the rule before the render of
    437671717 showed it worse; two gate rebuilds (15 min each, three lanes building) and the full pytest (14 min).
- Lessons: a done-when met to the letter made one case worse (render every changed building); timing a git-archive
  copy compares photos on with off; np.allclose at BNG magnitudes passes 5 m.

## Next
1. The next Unreal check pairs `131-walled-doors.json`; then the owner's answer on #131 (437671717), and close it.
2. #59: the shells the point cloud does see stay flat (ridgewood: Trefoil Way 53, 55 at 4.5 m; 18, 20, 23-33 at
   2.8 m). "Flat among pitched neighbours" is no rule: 21 of town-centre's 22 flat houses pass it (#59 comment).
3. #41: a one-side trim behind an offset test (candidates in the #41 comment). Then #30.

Helpers in the session's scratchpad `b16\` (may be gone):
- `cap131.py` (every region's building_meshes inputs, captured, the build stopped there: 11 regions in ~7 min, 3 at a
  time), `cap\<region>.pkl` (from 7efcd7b's build), `base\pipeline` (git archive 7efcd7b).
- `m131.py` (per building: door, floor, flight, blank ground-floor walls), `cmp131.py`, `chk131.py` (a door slid
  along each moved door's wall), `calls131.py` (buildings drawn, time), `prof131.py`, `face131.py` (what a door
  faces), `plan131.py` (a plan view), `probe131.py`, `one131.py`; mutant spec `mut131.py`.
- The reviewer's `reviewer-buildings-131\` (`lost131.py`: brute-force free bays; `glbcmp.py`: glbs by triangle).

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield\build` (main's).

## Blocked / waiting on user
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed). #110: the 3 flights capped at 8
  risers down a bank; #111: doors facing gardens; #119: the buildings pairs; #99: outbuildings from the LIDAR.
