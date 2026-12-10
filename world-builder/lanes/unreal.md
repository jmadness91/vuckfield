# Lane: unreal

Last updated: 2026-12-10 (session 12: #121 settle D121.1/D121.2, #122 D122.1 pushed, UNVERIFIED; town-centre profiled)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **The next check is the day's `-Full`**, called by the coordinator after textures' #107 lands (due by 00:20 on
  2026-12-11 at the latest). It carries #121 and #122 (`unreal/` changes: a -Quick would be full anyway), rebuilds all
  10 regions once (no `build/regions/<id>/inputs.json` yet), and re-shoots `baseline-full\` at the new settle.
  - The world level and the cameras settle 0.5 + 0.5 s (D121.1), the region levels 2 + 4 s (D121.2). Its diff against
    baseline-full (2fedd7e) mixes the day's batches and the builds' differences (#128), so it cannot test the settle:
    passes-121 did. Read flagged views' pairs as usual; a world view blurred, noisy or darker than its before with
    nothing in the run to explain it is a finding for #121.
  - Expected: shots ~11 min (was 16.7: region views 6.6 s each, world 1.5), afters ~0.7 (was 3.3); the pipeline
    step 10-16 min (every region once).
- Main is verified up to 351174a: full on 2fedd7e, quick on 351174a (STATE, "Unreal check").
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout, piped to `Saved\Vuckfield\run-<sha>.log` (Tee-Object), and follow the log with Monitor (grep
  `-oE` to cut lines: a `| cut` buffers them).
  - Tier 1, every push: `test_unreal_contract.py` (skips a region whose build `inputs.stale()` calls stale).
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 16.7 min on 351174a (pipeline 10.8 of it); ~4 min less after D121.1.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 60.9 min on 2fedd7e;
    walks at 5x (a failure walked again at 3x); `reports\full-<sha>\report.txt` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
  - The pipeline step rebuilds what the regions' own records call stale (D122.1), as `build changed` does.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels (#128: likely too high).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 and check.py; never rebuild build/ to push.
  No full pytest during a check. Never pipe a gate. Scripts through the Write tool.

## Done this session (12)
- #121 (D121.1, D121.2): d855f4a, review fixes d011200, region levels back to 2 + 4 s in this handoff. A shot settles
  0.5 + 0.5 s (50 frames each) on the world level and for cameras, 2 + 4 s on region levels; every shot waits for its
  whole PNG (IEND), not 1 s. Evidence in `unreal\Saved\Vuckfield\experiments\`: `settle-121` (sweep, 9 views),
  `passes-121` (38 world views cold, <= 0.04 % against another session on one build), `passes-121-town-centre` (two
  river views 0.13 % and 0.11 %: D121.2). New: `experiment.ps1 -Sweep` / `-Passes`, `settle_report.py`. UNVERIFIED.
- #122 (D122.1): eacef9b. check_plan's pipeline step asks `vuckfield.inputs.stale()`; `pipeline_inputs.json` gone.
  Reviewer PASS-WITH-NOTES (all fixed; 12 of 12 mutants of the fixes killed). UNVERIFIED.
- Profiled town-centre's build (cProfile, 601 s): roof fitting 56 % -> #124 (buildings: in-place cost line 2.19x,
  bit-identical on 260 captured calls); every region remakes the texture maps, 67-74 s each -> #125 (textures).
- Opened #121, #122, #124, #125, #128 (shots are deterministic across sessions; the 1.0 % threshold was set on build
  differences). Lessons: 7 (Process and Unreal).

## Done earlier (sessions 4-11; detail in this file at 0eb56c7, 1207d0c, 0123eb0, 57f7ea9 and cb78787)
- Checks PASS from 20cd5dd to 351174a. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check (91b0801), the camera sight test (now cameras.py).

## Next
1. The day's `-Full` at the coordinator's call (above); record it, caption the pairs, read the world views for #121
   and the pipeline step for #122; close both if they hold.
2. #128: shoot one build twice (or diff a quick run against a full on an unchanged build) and recalibrate
   `THRESHOLD_PCT`; then, per D121.2's consequences, measure the region levels' own noise (two 2 + 4 s passes in one
   session) before trying 0.5 + 0.5 s there again.
3. Full-run time after D121.1: the walks (19.9 min) are the biggest phase, then the pipeline (#124, #125). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
