# Lane: buildings

Last updated: 2026-12-11
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 19 parked #41 for the pause: a one-side trim behind an offset test on **`wip/buildings-41` (8224dda, base
  main 4b6a85e), not pushed**. The review FAILed the first version; Paws N Claws' step is fixed on the branch, The Oast
  House's lost kiln and the review's test gaps are open. D59.2 (`59-sawmill-close.json`) still UNVERIFIED in Unreal.

## Done this session (nineteenth buildings session, 2026-12-11)
- **#41 on `wip/buildings-41`** (full write-up: #41's comment of 2026-12-11). `outlines._trim` (end of `check_all`):
  a left outline (shared walls, rejected; not RUNS_ON) has one side moved in over open ground to the class's edge,
  other sides exact, unless it is a shared wall, splits it, leaves under half, has a touching neighbour over the same
  open ground in line, an offset of up to 10 m explains it (clear shift, or D49's vote widened to neighbours seen
  where drawn or moved), or what is left stands on a neighbour's roof (Ashgrove).
  - On the captures of all 56 left outlines: 8 trimmed (budletts 492854646; hempstead 464603929; new-town 454072680;
    ringles-cross 460347873; town-centre 421838035, 424171399, 462396005, 548750613), Paws 441743636 refused in line,
    25 offset (the ringles-cross row 484248781-785 and 471248309 among them), Ashgrove 488343698 a neighbour's roof,
    19 no trim, 2 RUNS_ON.
  - Built (before Paws was refused) against main's build: only those buildings, 4 neighbours' party walls, 1-2
    trees each, town-centre paving +31.8 m^2 (Freeman Forman's yard) and footway +6.1; roofs better on 7 of 8.
  - Camera file `world-builder/cameras/41-one-side-trims.json` on the branch (passes `cameras.py check`; drop
    `trim-636`, Paws, before pushing). Blender pairs `buildings-s19\r41\after\pairs\`. My mutants 21/21 killed.
- Review (FAIL, `reviewer-buildings-41\` in the scratchpad): Paws stepped 1.5 m out of line (fixed, 8224dda); The
  Oast House loses its kiln (open); D41.2's text (fixed); test gaps (open). The draft D41.2 is in #41's comment.
- Lessons: a side moved until a test passes stops at its tolerance; a run-on through other outlines reads a row as
  one roof; fixtures caught by another rule first; a per-outline trim steps its row (D49 again); build HEAD before
  asking for a review.

## Next
1. #41, The Oast House (462396005): fit the explicit kiln box (a hipped wing round the 11 m roundel, ~546963.5,
   121107.5) on the trimmed outline, per D48's lesson: if the cost prefers it, the wing search is to blame (no box
   lands on it once the outline is a plain rectangle): fix the search. Else an `owner-ask` with the trim-005 pair.
2. #41, the review's test gaps: the offset test turned 23 degrees at E0, N0 (its R1); a cut from the frame's min-a side
   (R19); a vote with exactly half (R9); a neighbour seen only where drawn (R8); a 1-2 m contact along the moved side
   (R7). Specs in `reviewer-buildings-41\mut_rv41.py`, `mut_real.py`. Then rebase `wip/buildings-41` on main (after
   textures' #127 materials: every region rebuilds), build HEAD, re-review, gate through the queue. Then #30.
3. The next Unreal check pairs `59-sawmill-close.json`.

Helpers in the session's scratchpad `buildings-s19\` (may be gone): `t41.py` (check_all on captures against main's,
every left outline's `_trim` note; `t41e.pkl` the latest), `notes41.py`, `vote41.py`, `bridge41.py`, `why41.py`,
`draw41.py` (plan views), `cams41.py`, `glbcmp41.py`, `cmpall.py`, `mdiff41.py`, `surf41.py`, `roof41.py`,
`oast41.py`, `oast41b.py`, `mut41.py`; `bmain\` (main's build, code eadf811f234fbe95, with `world\`), `bnew1\` (60a5956's).
Captures: `buildings-s18\cap41\cap_<region>.pkl` (pipeline unchanged since; recapture after #127's materials only if
outlines' inputs change). The worktree's `build/` is 60a5956's: rebuild before trusting it.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\` and, for
`--world` (world-level camera strings), `<dir>\world\`.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render). #131: 437671717's door in the row of doors, not on
  the stagger (close if agreed). #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119:
  the buildings pairs; #99: outbuildings from the LIDAR.
