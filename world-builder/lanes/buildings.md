# Lane: buildings

Last updated: 2026-12-10
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 15 handed off after pushing #124 (the roof fit's speed, output byte-identical) and #133's tests
  (de28913..c1b8c91; #124 and #133 closed). #105 (D105.1) is **PASS on b1741ff** (-Full, 14:42-15:37); its pair 09
  (town-centre 420045089's old wall, now blank on the ground floor) is #131's cost: see the #131 comments.

## Done this session (fifteenth buildings session, 2026-12-10)
- **#41, D41.1 (c8ae78a, docs):** the four outlines stay as OSM draws them, and no rule moves or trims one alone.
  - town-centre 471248309 is one of six houses drawn about 7 m NNE of their roofs (Oaklea Way 1, 3, 5, Church
    Street 27, 471248310): a local OSM offset, sent to #43 (town) with its shifts.
  - A per-outline move would make that patch jagged. A one-side trim puts 28 of the 56 left right but cannot tell
    too big from offset (it would halve ringles-cross 484248781/782/785): it stays on #41, behind an offset test.
- **#124 (de28913, review fixes de9ec8e):** `wings._costs` (one buffer), `_fit_all` (one np.where), `_with`,
  `roofs._local_offset` (chunked reads).
  - All 11 regions byte-identical to main's build at c8ae78a, apart from built_at and hempstead's T_roof_clay
    (#135: main made it two ways from the same inputs).
  - 1,999 captured town-centre fit_roof calls identical. 1.47x on fit_roof under the -Full (reviewer, alternating).
  - Review PASS-WITH-NOTES: the bits tests missed order and precision (10 of 13 survived). Fixed with an off-grid
    and a 600-sample house; `_costs` refuses a buffer unlike Z. Mutants: lane 13/13, reviewer 8/13 (5 equivalent).
  - No camera file or preview: nothing drawn changes.
- **#133 (44353ea, review fixes d8cb2ac, tests only):** two wings in line whose door heights differ (cells,
  heads), DOOR_EDGE_M at both ends of the stretch, and heights within Z_TOL_M crossing as one. Kills O2-O5, K3-K7,
  W4, W5, KC2. H2 and H3 are equivalent; KC1 survives with no consequence. #133 closed.
- Issues: #135 (textures: T_roof_clay not reproducible), #131 sized (329 doors moved off a walled wall).
- Lessons: an offset larger than a house hides its witnesses; bits tests need rounding sums; evidence after it
  exists.

## Next
1. #131 (p3, but it shows in the -Full): a walled door tries its own wall's other bays first. First measure how many
   of the 329 moved doors have a free bay on their wall, and how many walls a raised floor leaves blank.
2. #59: the shells the point cloud does see stay flat (ridgewood: Trefoil Way 53, 55 at 4.5 m; 18, 20, 23-33 at
   2.8 m). "Flat among pitched neighbours" is no rule: 21 of town-centre's 22 flat houses pass it (#59 comment).
3. #41: a one-side trim behind an offset test (candidates in the #41 comment). Then #30.
4. #124 left: `_masks_and_heights` (27 s) and `_refine`'s consider loop; the end-to-end gain on a quiet PC.

Helpers in the session's scratchpad `b15\` (may be gone):
- #41: `cap41.py` (a region's outline-check inputs), `scan41.py` (move rule), `trim41.py`, `var41.py` (a variant
  against the captured checks), `patch41.py` (best-shift arrows round a point), `three41.py`, `m41\*.png`.
- #124: `cap124.py` / `bench124.py` (every fit_roof call of a build, captured and replayed, compared as pickles),
  `cmp124.py` (two builds byte for byte), `glbraw124.py`, `glbimg124.py`, `clay124.py` (one image in every region).
- #133: `probe133*.py`; mutant specs `mut124.py`, `mut133.py`; the reviewer's `rev124\rmut124.py`, `rmut133.py`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield\build` (main's).

## Blocked / waiting on user
- #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119: the buildings pairs; #99:
  outbuildings from the LIDAR (owner asks, unanswered).
