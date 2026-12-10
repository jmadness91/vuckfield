# Lane: buildings

Last updated: 2026-12-10
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 14 handed off after pushing #105 (D105.1) as 0bf16f7, UNVERIFIED in Unreal: the next check shoots
  `world-builder/cameras/105-door-ties.json` (11 cameras). #81's glb test is on main (9889b8c). #96 is closed on its
  Unreal pairs.

## Done this session (fourteenth buildings session, 2026-12-10)
- **#81's real-data test** (a8247fe..9889b8c, tests only): `test_built_doors_over_their_ground_read_from_the_glbs`
  reads each door's sill and ground from the glbs. Each landing must stand at its door, level, on the outside, across
  the leaf. No flight where a door stands within 0.15 m of its ground. Each bare door must show its no-room reason
  (building, carriageway, paving). Two review rounds, the second PASS-WITH-NOTES with its notes fixed: 25 of 32
  mutants killed, 6 equivalent, 1 open (doors past a region's edge: #126). Full pytest 1,327 passed.
- **#96 closed** on the -Full pairs (2fedd7e): all eight read right.
- **#105 (D105.1, 0bf16f7):** a door's bay is read along its wall's run. A tie (1 cm) goes to the later bay. A door can
  stand across a straight joint (a gable end's ridge cut) as one quad, and its plain cell runs on over the next piece.
  - 805 of 6,181 doors move (758 by one bay), 296 now stand across a joint, flights 712 -> 706.
  - #96's alone-vs-shared moves: 36 -> 12, all from storey changes.
  - Review round 1 PASS-WITH-NOTES; fixes: the cell snap (5 cm), tests (tie width, snaps, tall door, cell, one quad),
    text, D81 marked superseded in part, stable argsort in the glb door readers. Round 2 PASS-WITH-NOTES, its notes fixed (S7, B1 now killed); open: #133 (runs of differing door heights untested).
  - Blender pairs: `previews\b105\after\pairs\`, `previews\b105g\after\pairs\` (new-town 444450228: a gable end's
    door now in its middle bay).
- Issues opened: #126 (town + buildings: a door past its region's edge stands on ground the neighbour draws 9 cm
  lower), #131 (a walled door leaves its wall before trying its other bays: town-centre 420045089).
- Lessons: a real-data count bounded by the build's own count; keep mutants' built outputs.

## Next
1. #41: measure the two whole-building offsets (town-centre 471248309, 488343698) and the two one-sided trims
   (421838035, 479583825); draw them on a sheet (`tools/outline_sheet.py`). Then #59, #30.
2. #124 (from the unreal lane's profile, after #105, before #59): `wings._search` recomputes one large array per
   candidate set; a reusable buffer was 2.19x faster on 260 captured calls with identical choices (about 75 s off
   town-centre's 610 s build). Bench script in the issue.
3. #131 (p3): a walled door tries its wall's other bays first.
4. #133 (p3): test a run whose pieces differ in door heights (#105's untested gate; 0 of 20,016 shares refused on
   real data). Also from #105: west-park 430027296's door turns a 1.6 m open edge 6 m away into a 0.1 mm one
   (sliver order; the house is open either way, review round 2).
5. textures.py:118 (textures lane's) still says "a door lies whole on its wall piece (#80)": since #105 it may
   cross a joint. Told the coordinator.

Helpers in the session's scratchpad `b14\` (may be gone):
- `mutrun.py` / `remut.py`: rebuild a region's buildings.glb from a captured building_meshes call with a monkeypatched
  mutant and run the glb tests; rerun a test on saved mutant outputs (`r81\m*`).
- `dump105.py` + `cmp105.py`: every drawn door per way, code A vs B on captured inputs; `glbcmp105.py`: the same on
  two built glb sets; `tie105.py`: moved doors by tie kind; `e105.py`: #96's alone-vs-shared door moves for any SRC.
- `mut105.py`: mutants of roofs.py against test_doors in a copy (forces sys.path: an editable install otherwise
  loads the worktree's code, and every mutant "survives").
- `cam105.py`, `cam105b.py`: camera entries in front of a moved door.
- Captures of #96's build inputs: `...\1965774a-...\scratchpad\b13\cap\`; the reviewer's #105 scripts: `rev105\`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield\build` (main's).

## Blocked / waiting on user
- #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119: the buildings pairs; #99:
  outbuildings from the LIDAR (owner asks, unanswered).
