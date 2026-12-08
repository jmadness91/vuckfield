# Lane: buildings

Last updated: 2026-12-08
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, textures (facades, doors) and the building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Session 6 handed off after pushing #55, #52 and #53 (c16837d, D63-D65), all UNVERIFIED in Unreal; the unreal lane
  has the views (below). Nothing is on a wip branch.

## Done this session (sixth buildings session, 2026-12-08)
- **#61, D62 (b5f391e): a roof whose wings hide a higher wing is searched one wing further.** Unreal PASS on b5f391e
  (pairs `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\roofs-61-b5f391e\`): 52 New Town's hip shows.
  3 of 5,983 roofs move (new-town 1, harlands 2), none worse; hiding 46 -> 43. Review FAIL (decision number, `_hides`
  untested, pairs judged whole), then PASS-WITH-UNVERIFIED. **Closed.** Its lean-to step is #70.
- **#63 closed** on Unreal PASS of c9b74c2 (`...\pairs\semis-63-c9b74c2\`). Framfield Road's slate east end is
  119-129, a separate block 1.03 m from 117 (not D60 splitting a terrace). Seam-split semis -> #69.
- **#55, D63 (b5a6eb4 + fixes 0dd3bc9, c16837d): wall boxes.** The lower roof must be a wing deep along each ridge
  line (read exactly); a wall-box wing drawing a ledge is refused. Ledged roofs 124 -> 105, each region and roof as
  without wall boxes (Done-when 3 / 8 / 17 met); 37 roofs move, 32 had a ledge, 5 without one move <= 0.032 m. The
  Highlands keeps its gables. Review FAIL (depth read on a grid, rounded up; veto refused sets for other wings'
  ledges), then PASS-WITH-UNVERIFIED. The 5 small moves: accepted (the coordinator's call, invisible). **UNVERIFIED
  in Unreal**; open for the check.
- **#52, D64 (5721254 + 2e90748, 5d8cbae): offset outlines' roofs sampled at the recorded shift**, and the ok halves
  of groups left offset with them. 24 roofs move: the 19 offsets (rms 0.504 -> 0.365, cover 0.92 -> 0.99, ledges
  3 -> 0) and 5 ok halves (three of four semis now match; 424326307/303 wait on #71). Review PASS-WITH-UNVERIFIED
  twice. **UNVERIFIED in Unreal**; open for the check.
- **#53, D65 (a7648bf + 052764a): Holy Cross's spire.** Places of worship may carry a spire (a hip on a squarish box
  <= 8 m, up to 25 m rise, 80 deg). Holy Cross: tower to 12.0 m, spire to 21.4 m (was a 59-deg gable, the spike);
  no other roof changes. Review PASS-WITH-UNVERIFIED twice. **UNVERIFIED in Unreal**; open for the `holy-cross` view.
- Issues opened: #69 (seam semis), #70 (52 New Town lean-to step), #71 (`roof:orientation` ignored).
- Checks before each push: all eight regions rebuilt on main, full pytest (626, then 636 passed), check.py.

## Next
1. The Unreal check of c16837d (#55/#52/#53). Views sent to main: ringles-cross garages 874824086 (548053, 122817),
   7 Harlands Mews, the Police Station (449581736), 9 Longbury; 15 Cambridge Way, 11 Arun Path, 2a The Drive,
   west-park 454735518; the `holy-cross` view. Close #55/#52/#53 on PASS (the coordinator passes on the verdict).
2. #71 (`roof:orientation=across` turns a tagged gable; the offset semi 424326307/303), then #70 (the lean-to should
   stop at the hip's eave line, or show the step is the LIDAR's), then #69 (seam semis).
3. #41's remainder (21 shared walls, 31 rejected redraws; session 5 judged the rejected ones honestly rejected on
   the contact sheets: needs `tools/outline_sheet.py` and an eye), #47, #59, #8, #30.

Helpers (scratchpad `b6\`, may be gone): `fitall.sh TAG CODE [regions]` (roof_report fit, `P=` processes, with a
copy of any pipeline), `run.py`, `prof.py REGION ID` (a roof's wings and LIDAR grid, any code copy), `port.py BASE
NEW TARGET files` (carry a change onto another copy), `framfield.py` (a terrace's groups and materials). Fits on
disk: `fit_main.json` (adc0b93), `fit_d61b.json` (b5f391e), `fit_gA.json` (+#55), `fit_gfin.json` (c16837d's
roofs), `fit_nowall.json` (no wall boxes). Use the lane venv (`pipeline\.venv\Scripts\python -I`).

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
