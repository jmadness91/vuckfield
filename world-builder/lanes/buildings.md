# Lane: buildings

Last updated: 2026-12-11
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 17 handed off after pushing #59 (D59.1) as fa6d41a..dd94cef, **UNVERIFIED in Unreal** (cameras
  `world-builder/cameras/59-trefoil-shells.json`). The point tops are in data/cache and the CI seed.

## Done this session (seventeenth buildings session, 2026-12-11)
- **#59, D59.1 (fa6d41a; review fixes fc73909, dd94cef):** a home fitted flat, or as flat wings, with scaffold
  standing on a flat deck is a 2020 shell and takes the default roof (`roofs._scaffolded`). New data:
  `point_tops_2020.tif` per region (the highest
  return of a multi-return pulse per 0.5 m cell, cm over the DTM; `tools/point_classes.py`, `outlines.PointTops`,
  `load_tops`); manifest `roof_shells` {not_seen, scaffolded, point_tops}.
  - Takes exactly six of 95 flat roofs in eleven regions (the review: of 1,553 flat or complex): Trefoil Way 18, 20,
    53, 55 (house default, tops ~7.1 m) and the flats at 23-33, 35-51 (apartments default, tops 12.9 / 14.1 m: #141).
  - Ridgewood's buildings.glb changes in those six only; every other file and region byte for byte.
  - Review PASS-WITH-NOTES, notes fixed (cells past the walls read over the highest wing within reach; 8 tests
    added), re-check PASS. Mutants 24/24, 11/12, reviewer's 14/16. Blender pairs `buildings-s17\r59\after\pairs\`.
- Lessons: look at the points before choosing what to read from a raster made of them; a tool that remakes a shared
  cache file for every region can change a region made from other inputs (budletts' classes); junction in a copy.

## Next
1. The next Unreal check pairs `59-trefoil-shells.json` (the owner judges the two blocks of flats: #141).
2. #59 stays open for Sawmill Close (ridgewood 1322256901, 1322256897: flat, `building:levels=2`, no scaffold read);
   look at them in the points (`buildings-s17\side59.py`), then close #59 or rule.
3. #41: a one-side trim behind an offset test (candidates in the #41 comment). Then #30.

Helpers in the session's scratchpad `buildings-s17\` (may be gone):
- `cap59.py` (every fit_roof call, the outline checks and the LIDAR of a region's build, stopped at shared_roofs:
  11 regions in ~13 min one at a time), `cap\<region>.pkl` (8c759dc), `laz59.py` / `laz\<region>.npz` (the LAZ
  points per region, 41 s for both tiles), `pc\<region>\` (the tool's output).
- `side59.py` (side views of the returns round a building), `feat59.py` / `rank59.py` (per-building point features),
  `rule59.py` (the rule from the points), `refit59.py` (every captured call refitted), `build59.py` (a build reading
  tops from a folder), `install59.py` (tops into data/cache, sha-checked), `glbcmp.py`; mutant specs `mut59.py`,
  `mut59b.py`.
- `base\`: a git archive of 8c759dc (its data/cache junction removed); `bbase\`, `bnew\`: ridgewood built at 8c759dc
  without and with #59 (`regions\ridgewood\`, for render_glb `--build`).

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\`.

## Blocked / waiting on user
- #131: 437671717's door in the row of doors, not on the stagger (close if agreed). #110: the 3 flights capped at 8
  risers down a bank; #111: doors facing gardens; #119: the buildings pairs; #99: outbuildings from the LIDAR.
