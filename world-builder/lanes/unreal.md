# Lane: unreal

Last updated: 2026-12-10 (session 13: the day's -Full on b1741ff PASS, 55.4 min; #121 #122 closed; #128 measured; #136)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to b1741ff** (full, 2026-12-10 14:42-15:37). Next full due by 14:42 on 2026-12-11; a -Quick
  per batch at the coordinator's call. Budletts has its own level (PASS) but is not in the world until town's join.
- Every region now has its D108.2 record: the next check's pipeline step rebuilds only what later pushes make stale.
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout, piped to `Saved\Vuckfield\run-<sha>.log` (Tee-Object), and follow the log with Monitor (grep
  `-oE` to cut lines: a `| cut` buffers them). The editor log's VUCKFIELD markers time the phases
  (the scratch `phases.py` of session 13 grouped them; worth a Scripts tool if a third run needs it).
  - Tier 1, every push: `test_unreal_contract.py` (skips a region whose build `inputs.stale()` calls stale).
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 16.7 min on 351174a (pipeline 10.8 of it); ~4 min less after D121.1.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 55.4 min on b1741ff:
    pipeline 14.8, levels + world 6.6, shots 12.5, afters 0.5, walks 20.9; `reports\full-<sha>\` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
  - The pipeline step rebuilds what the regions' own records call stale (D122.1), as `build changed` does.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Keep 1.0 % for now (#128): a fresh-import
    session's shots differ from a cold load's of the same build by up to 0.95 %.
  - A flagged region view: read it against its world twin (the region level lacks neighbours' crowns and land).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 (12 min) and check.py; never rebuild build/
  to push. No full pytest during a check. Never pipe a gate. Scripts through the Write tool.

## Done this session (13)
- The day's `-Full` on b1741ff: **PASS**, 55.4 min (60.9 before); recorded in STATE and `unreal-checks.md` (3418347).
  Carried #105 (doors), #107 (woods' floor), #121, #122, #123, #41 and budletts' first level. 27 of 132 views over
  1 %, all #107 or #105; baseline-full now b1741ff.
- Pairs captioned: `pairs\105-door-ties-b1741ff\` (PASS on b1741ff; 09 CHECK for buildings: a wall's ground floor
  now blank) and `pairs\107-woods-floor-b1741ff\` (PASS on b1741ff; sunlit litter reads orange: 05, 07; textures asked).
  Commented on #105 and #107 (they stay with their lanes).
- #121 closed: world shots at 0.5 + 0.5 s match their region twins at 2 + 4 s to 0.01 %; shots 12.5 min (16.7).
- #122 closed: 11 regions rebuilt once, all now current by `inputs.stale`; the surround rebuilt in the run.
- #128 measured (comment on the issue): rebuilds of forge-rise and new-town from b1741ff byte-identical; within a
  session town-centre's views differ <= 0.04 %, cold 0.5 + 0.5 s vs 2 + 4 s <= 0.022 % (-> #136); across sessions the
  full's own shots differ from a cold load's by median 0.3 %, max 0.95 % (likely async compilation/streaming during
  the full's fresh imports; untested). Evidence: `experiments\noise-128-world`, `experiments\noise-128-town-centre`.
- Opened #136 (region levels to 0.5 + 0.5 s, ~9 min a full). Lessons: 2 (Unreal).

## Done earlier (sessions 4-12; detail in this file at 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787 and 3418347)
- Checks PASS from 20cd5dd to b1741ff. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check (91b0801), the camera sight test (now cameras.py), #121 (D121.1/2:
  settle 0.5 + 0.5 s on the world level, 2 + 4 s on region levels; PNG wait), #122 (D122.1), town-centre profiled
  (#124, #125).

## Next
1. The next check at the coordinator's call (a -Quick per batch; the -Full by 14:42 on 2026-12-11).
2. #128: make the check wait for asset compilation and texture streaming before a level's first shot (nothing in
   `vuckfield_ue` waits today; distance fields still compiled at 14:52 in the full), then shoot one build twice again
   (fresh-import session vs cold load) and set `THRESHOLD_PCT` from it.
3. #136: one wooded region level measured the same way (forge-rise or harlands), a decision, REGION_SETTLE to 0.5 +
   0.5 s. Then the walks (20.9 min, now the biggest phase), #124/#125 (town-centre's 830 s is the pipeline step). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
