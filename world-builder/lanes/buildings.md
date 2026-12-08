# Lane: buildings

Last updated: 2026-12-08
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, textures (facades, doors) and the building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Session 5 handed off after #63 (D60). #61 is half built on the pushed branch `wip/buildings-61` (7749df6, on
  origin/main 1b8bfac; wings.py and test_wings.py only).

## Done this session (fifth buildings session, 2026-12-08)
- **D54 (#59) verified in Unreal** on 20cd5dd (all 8 regions): Hereford Way's tower gone, Trefoil Way 59/61 pitched;
  pairs `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\buildings-d54-20cd5dd\`. Looks: the owner's.
- **#41, D59 (8cfb1da; tools 1486c1d): touching outlines judged together.** Unreal check PASS on 1b8bfac (pairs
  `...\pairs\outlines-41-1b8bfac\`: the Swindells/Topps Tiles/J&S/Howdens row's back one straight wall 3-6 m in).
  - Shared walls 39 -> 21, redrawn 37 -> 57, offset 15 -> 19; 20 outlines change (town-centre 18).
  - Roofs over them rms 0.38 -> 0.26, none worse by > 0.1 m; defects 0; town-centre ledged roofs 53 -> 54.
  - Review FAIL (D56 taken, ledge account, ok members trimmed into roofs, lawn added, steps at party walls), then
    PASS-WITH-UNVERIFIED. #41 stays open for the 21 shared walls and 31 rejected redraws.
- **#63, D60 (owner: semi halves match): houses sharing a roof take one roof material.** Touching pitched-house
  pairs with two materials 1,004 -> 10 (the 10 are different heights, left apart); clay share 0.446 -> 0.443; roof
  fitting unchanged. Review FAIL (shop rows matched, lowest-eave test, self-measured counts, slate-leaning clarity),
  then PASS-WITH-UNVERIFIED (c9b74c2). **UNVERIFIED in Unreal**; #63 stays open for its Trefoil Way pair.
- **Tools:** `tools/roof_report.py` records ledges (D50) and hidden wings (#61) in every fit and compare;
  `tools/outline_sheet.py` draws the outline check's contact sheets. Both import their own checkout's pipeline.
- **#61 (not on main):** a targeted swap-and-add search for roofs whose chosen wings hide a higher one
  (`wings._hides`, `wings._improve`). new-town 424502977's hip shows (rms 0.433 -> 0.362); 3 roofs move in all,
  none worse, no new ledges; hiding roofs 46 -> 43. A search widened for every roof moved 74 more (some into flat
  boxes with bumps) and was dropped.

## Next
1. The Unreal check of #63 (Trefoil Way 59/61 and 19/21 one material; High Street rows unchanged).
2. #61: check out `wip/buildings-61`, rebase; roof_report fit/compare/defects against main; add a real-data test
   (new-town 424502977 `hidden == 0`, rms < 0.40); reviewer; push. Then #55 (wall boxes measured along the ridge
   line; ledged roofs to the no-wall-box counts).
3. #52 (offset outlines' roofs sampled at their recorded shift: `fit_roof(..., shift=)` from build's
   outline checks, and roof_report's `roof_rms` the same), #53 (Holy Cross's spire), #41's remainder.

Helpers (scratchpad, may be gone): `b5\fitall.sh TAG CODE` (roof_report fit, 4 regions at a time, with a copy of
any pipeline), `b5\prof61.py REGION ID` (a roof's wings and its LIDAR grid), `b5\verdicts.py` (outline verdicts
against saved manifests). Use the lane venv (`pipeline\.venv\Scripts\python -I`): `python` on PATH is the
`c:\source\vuckfield` checkout's venv and imports that checkout's code.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
- #61's owner question (is a hidden hip acceptable for now) is moot once the wip branch lands.
