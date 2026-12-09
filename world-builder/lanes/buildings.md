# Lane: buildings

Last updated: 2026-12-09
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades and doors (placement; textures are the textures lane's, D70) and the
building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Paused by the owner after #78 went to main (212610c..f458d11), UNVERIFIED in Unreal. #79 is on `wip/buildings-79` (b6246ec),
  its review FAILed; the fixes to make are listed on #79.

## Done this session (ninth buildings session, 2026-12-08/09)
- **#78 (p2, back from the unreal lane): wall and roof vertex normals facing into the building.** Three causes, fixed in
  roofs.py and meshes.py; `_wall_bands` untouched for the textures lane's #80/#83/#84:
  - `_clip_band`'s crossing extrapolated past an edge's end (t > 1) when a point within EPS_M of the cut was kept: a
    sliver folded back over the wall (3 Shepherds Way: -1.06e-6 m). t is clamped.
  - zero-area triangles (fans and earcut across collinear points, a door notch at the eave): `Part.without_slivers`
    removes those under 1e-6 m^2 (float64 and float32; roofs also in plan) by an edge flip, so the part stays closed.
    The first version deleted them; its review FAILed (T-junctions, a watertight test red).
  - needles tilted neighbours' normals up to 30 deg: `_from_part` weights vertex normals by area.
  - nine regions: flipped normals 351 -> 0, faces off > 8 deg 533 -> 0, zero-area 1,141 -> 0, non-manifold edges
    town-centre 144 -> 1; open edges +2.6-7.6 % (T-junctions within 1e-5 m, mostly); doors unchanged. Re-review
    PASS-WITH-UNVERIFIED. Blender pair `previews\b78\after\pairs\` (eye height: the wedge is gone).
  - side finding passed to town: flipped normals in roads (55), water (43), rail (1), trees (450) glbs.
- **#79: ledges from ordinary wings.** Refusing ledged sets (D63-style) fails town-wide (56 roofs > 0.1 m worse, 24
  flat); preferring ledge-free sets moves 46, 41 worse. The run-on (draft D77): 13 roofs, none worse, ledged 106 -> 92.
  Review FAIL (false ledges from the `ledges` fix, `_open_sides` vs `ledges`, LIDAR never read under 1 m, numbering).
- **#77 closed, not planned** (coordinator's call): on today's code charging the free wing moves 93 roofs, 42 worse,
  ledged 106 -> 121, the garages not at all. A narrower idea (free only if no box runs past the footprint) is drafted
  in `b9\code_x77n`, unmeasured.
- **#72 closed** on the Unreal PASS of 01a4fd5; #74 noted (PASS; open for 7 Harlands Mews' face and Hempstead Road
  470803646's phantom gable).
- **#47 re-measured** on 41c940c: 573 -> 453 m^2 of paving, unchanged; the decision stays the owner's.
- **#41**: contact sheets redrawn (21 shared walls, 31 rejected), commented: two likely offsets (town-centre 471248309,
  488343698) and two one-sided trims (421838035, 479583825) to try.

## Next
1. #79: fix the review's findings on `wip/buildings-79` (comment on #79 lists them; rebase, renumber D77 if taken),
   re-fit nine regions, re-review, push.
2. Review textures' `_wall_bands` batch (#80 #83 #84c: door and window moves) when the coordinator relays it.
3. #41's four candidates; then #59, #8, #30 (read their last comments first).

Helpers in the scratchpad `b9\` (may be gone):
- **Fitting:** `fitall.sh TAG CODE` (roof_report fit of nine regions from a code copy), `run.py`, `moved.py A B`;
  fits `fit_base.json` (41c940c), `fit_c79m.json` (ledges fix alone), `fit_c79b.json` (wip/buildings-79), `fit_x77f.json`.
- **Inputs and probes:** `rb.py` (region inputs, cached `rb9_*.pkl`), `show.py`, `plotroof.py OUT.png REGION/ID...`
  (CODE=dir: LIDAR, wings, drawn - LIDAR), `ledgeclass.py` (each ledge's side and kind), `defects_some.py`.
- **Meshes (#78):** `allglb.py BUILD` (normals and zero-area per glb kind); the reviewer's `r78\` (open78, tj78,
  hole78b, count78).

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield-unreal\build` (main's).

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
- Lion Mews' alternating ridges (#71, `roofs-71-69-f13abb8\` 07-08): do they look right?
- #47: should Holy Cross's forecourt paving come back (573 -> 453 m^2 since its outline was redrawn)?
