# Lane: buildings

Last updated: 2026-12-08
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades and doors (placement; textures are the textures lane's, D70) and the
building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Session 7 handed off after pushing #71 (D67), #70 (D68, closed as the LIDAR's) and #69 (D69) in one batch, all
  UNVERIFIED in Unreal; the unreal lane shot befores on 5956fe6 (`experiments\before-71-70-69-c16837d\`, 32 views).

## Done this session (seventh buildings session, 2026-12-08)
- **#55, #52, #53 closed** on the Unreal PASS of 5956fe6 (c16837d; pairs
  `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\roofs-55-52-53-c16837d\`). Two of D63's roofs are worse
  than their ledges (ringles-cross garages 874824086: one slope to a tall gable; 7 Harlands Mews 442957842: a flat-
  topped wing where the LIDAR shows a cross gable): **#74**.
- **#71, D67: `roof:orientation` read.** 124 buildings carry it; a tagged gable across is `gabled_x`, unless the
  other way fits with < 0.85 of its rms (Lion Mews 1, 4, 7; Bolton Close's square units). 73 roofs move, all
  tagged (town-centre 14, new-town 23, west-park 36): rms 0.601 -> 0.337, 64 better by > 0.1 m, 5 worse by <= 0.014.
  Oaklea Way 15/17 (#52's fourth semi) match. Review PASS-WITH-UNVERIFIED; it found the 2 m eave floor lifting steep
  roofs' ridges 0.5-0.7 m (**#72**). Real-data test `test_tagged_gables_on_real_roofs`.
- **#70, D68: closed as real.** A rule ending a lean-to at a higher wing's eave line moved only 52 New Town, but its
  review FAILed it: the LIDAR drops at the lean-to's end, and the clip tripled the error in that strip. Rule taken
  out; roof_report keeps `steps` (faces a wing's end draws on a higher roof: 227 roofs, 34 lean-tos), probed at 0.3 m.
- **#69, D69: seam semis matched.** Each region fits and reads the houses across a seam touching its own (up to 40 m,
  inside its LIDAR) and chooses materials over both; manifests list `roof_seam_pairs`; `test_world.py` pairs every
  region's list with the drawing region's. 13 groups (53 houses) cross seams, all one material from both sides (7 had
  two). Review FAIL: the rebase collided with town's D66 on a local name (`near`) and crashed every build; fixed
  (renamed, reach bounded by the LIDAR: nursery-lane's cache reaches 10 m), lesson added.
- Checks before the push: all eight regions rebuilt on the rebased tree, full pytest, check.py.

## Next
1. The Unreal check of this batch (views sent to main; befores shot). Close #71, #70 (as real) and #69 on PASS.
2. #74 (D63's two worse roofs: an L's gable boxed over its missing quadrant; a flat wing over a cross gable), #72
   (a floored eave should keep the ridge: Oaklea Way).
3. #41's remainder (needs `tools/outline_sheet.py` and an eye), #47, #59, #8, #30.

Helpers (scratchpad `b7\`, may be gone): `fitall.sh TAG CODE` (roof_report fit of all regions from a code copy),
`run.py`, `moved.py A B` (every roof that differs), `rb.py` (region data cached as rb5_<region>.pkl), `p70b.py`,
`grid.py REGION ID` (LIDAR grid), `p71.py` (both gable fits per tagged building), `dump.py` + `sheet.py` (top-view
before/after roof sheets), `where.py` (BNG positions). Fits: `fit_base_t.json` (5956fe6), `fit_o71b.json` (#71),
`fit_o70b.json` (the rejected #70 rule). Lane venv: `pipeline\.venv\Scripts\python -I`.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
