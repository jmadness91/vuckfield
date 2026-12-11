# Lane: buildings

Last updated: 2026-12-11
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 18 handed off (context long) after pushing #59's last case (D59.2) as 2eb6607..e4192e0, **UNVERIFIED in
  Unreal** (cameras `world-builder/cameras/59-sawmill-close.json`; the coordinator sends its pairs, likely from the
  pause's -Full); #59 closed. D59.1 is QUICK-VERIFIED on 73a3168 (pairs `59-trefoil-shells-73a3168\`). #41 started:
  captures on main only, no code.

## Done this session (eighteenth buildings session, 2026-12-11)
- **#59, D59.2 (2eb6607..e4192e0; #59 closed):** Sawmill Close's 1322256901 and 1322256897 are no shells. They are
  new houses standing partly over the old sawmill's sheds, which the 2020 point cloud saw running on past their walls.
  A home whose outline check is rejected as "runs on past the window" (`outlines.runs_on`) takes the default roof
  (`roofs.fit_roof`'s `replaced`; manifest `roof_shells.replaced`). Exactly these two of 8,778 checks in eleven
  regions.
  - Ridgewood's buildings.glb changes in those two only. Every other file and region is as main's but the manifest's
    new counter (gate build against a copy of the unreal lane's build of 73a3168, its code part checked). Full pytest
    1679 passed.
  - Review PASS-WITH-NOTES, notes fixed (one `runs_on`; the region tests fail on a fresh build without their counter,
    via `inputs.stale`; wings and groups tested; caveats in D59.2), re-check PASS. Mutants: mine 11/11
    (`mut592b.py`); the reviewer's 6/9 before the fixes, 15/15 unit and 3/3 on rebuilt data after. Blender pairs
    `buildings-s18\r592\after\pairs\`.
- Lessons: a baseline built before a rebase is not the base (check its code part); a region test must not skip a fresh
  build missing its key; `merge=union` doubled an edited unpushed decision on a rebase (run check.py after a rebase).

## Next
1. The next Unreal check pairs `59-sawmill-close.json`.
2. #41: a one-side trim behind an offset test. Recaptured on main (fb667af): `buildings-s18\cap41\cap_<region>.pkl`
   (ways, point classes, checks, owned, roads; `cap41.py`, seconds a region with the worktree's alignment caches).
   Session 15's `trim41.py` / `scan41.py` rerun on them (`trim41.txt`, `scan41.txt`): the same 8 clean candidates,
   each with a one-side trim (town-centre 421838035, 462396005, 548750613, 420045093, 441743636, hempstead
   464603929, new-town 454072680, ringles-cross 460347873); 28 of the 56 left outlines take one; 4 rejected would
   move. Next: the offset test that refuses the trims an offset explains (ringles-cross 484248781/782/785, town-centre
   471248309), then measure, render, camera file `41-<slug>.json`, review, queue. Town's #142 and textures' #127
   materials are pipeline pushes due today: rebuild after rebasing before trusting numbers. Then #30.

Helpers in the session's scratchpad `buildings-s18\` (may be gone):
- `saw59.py`, `plan59.py` (plan view of the class-6 returns round a point, every outline labelled), `chk59.py` (an
  outline check from a capture), `scan59.py` (every verdict in eleven captures), `refit592.py`.
- `codehash.py` (the code part of a pipeline copy's inputs: is a baseline the base?), `cmpall.py` (every region's files
  and manifest against a baseline), `glbcmp.py` (s17's, reading `cap\<region>.pkl`'s calls), `waitfor.py` (wait for a
  log line); mutant specs `mut592.py`, `mut592b.py`; `b3check.py`.
- `bmain2\regions\`: main's build at 73a3168 (a copy of the unreal lane's); `base2\`: a git archive of 73a3168.
- s17's captures (`buildings-s17\cap\`, `laz\`, `side59.py`) are still the 8c759dc ones.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\`.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render). #131: 437671717's door in the row of doors, not on
  the stagger (close if agreed). #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119:
  the buildings pairs; #99: outbuildings from the LIDAR.
