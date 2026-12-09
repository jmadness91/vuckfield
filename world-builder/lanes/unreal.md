# Lane: unreal

Last updated: 2026-12-09 (session 11: check tiers #103, full-precision UVs #102)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`. Runs the Unreal
check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Check tiers (D89, #103). Message the coordinator before launching; give a background run a 7,200,000 ms timeout.
  - Tier 1, every push: `test_unreal_contract.py`. CI builds every region, so it always runs there; locally it
    skips with VUCKFIELD_TEST_BUILD=0 or a build/ older than the pipeline's inputs.
  - Tier 2, per batch: `unreal\Scripts\build_headless.ps1 -Quick`. World level only, viewpoints near the change,
    150 m smoke walk; recorded as quick-verified.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. Everything; walks at
    5x, a failure walked again at 3x; then `reports\full-<sha>\report.txt` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. Afterwards `pairs\<file>-<sha>\` (diff %, stub captions.txt: fill it in).
  - Quick runs' world shots are diffed against `previous\` (`reports\quick-<sha>\`).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change. Format in
  `unreal\Scripts\cameras.py`'s docstring: per camera "camera" (world cm "x,y,z,pitch,yaw"), or "from" (BNG
  "E,N[,h|<h>aod]") with "look" or "bearing" [+ "pitch"]; "note". Check one: `python -I unreal\Scripts\cameras.py check
  <file>` (places it on build/, sight-tests it, re-aims a blocked one). Done files: `Saved\Vuckfield\cameras_done.json`.
- Record each run in STATE's "Unreal check" with its tier. If the script's parent dies the editor runs on: wait for it
  to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand (lessons).
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 and check.py; never rebuild build/ to push.
  No full pytest during a check. Never pipe a gate (`check.py | tail` hid a failure once).
- Close views by hand still work: `experiment.ps1 -Level world -Camera "id=x,y,z,pitch,yaw"`, `-CamerasFrom` now takes
  several specs.

## Done this session (11)
- #102 (D90) pushed as 8718283: full-precision UVs, wide meshes without distance fields (one rebuild with Nanite off),
  map-check asserts for UV precision and vertex colours, surround UVs from the world origin (94,000 -> 4,600 tiles).
- Tier 1: the contract test (moved the bounds test into it); found #104 (town-centre platform wall UVs at 224,000).
- Tiers 2 and 3, camera registry, prestart/ready/go, quick records, cameras_done, shots_report (pairs, diff report),
  fast walks with fallback, experiment.ps1 multi-spec (D89). `world-builder/cameras/89-pavement-ends.json` (#89's 8).
- Pruned `Saved\Vuckfield\before-<sha>\` copies (the diff baseline replaces them).

## Done earlier (sessions 4-10; detail in this file at 0eb56c7, 1207d0c, 0123eb0 and 57f7ea9)
- Checks PASS from 20cd5dd to e72882f (STATE). pick_cameras.py, experiment.ps1 -CamerasFrom, #16, #38 (D55), #33, D57's
  partial checks, #29 (D36), the map check (91b0801), the camera sight test (now cameras.py).

## Next
1. The first full check under D89 on the coordinator's go: #102 changed `unreal/`, so full. It covers #89 (D88) and
   whatever is on main; it is the first `baseline-full\` for diff reports (seeded from e72882f's screenshots).
   Confirm: every mesh full-precision, the surround textured, COLOR_0 shown once textures' ground batch lands.
2. Measure the first -Quick run against 15-20 min; if over, the levers are in D89's Revisit.
3. `before-ground-e72882f` (textures' ground batch): superseded once textures commits its camera file with the batch.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (after #102's full check shows the surround's texture).
- #62: does the black past a region level's edge matter (check levels only)?
