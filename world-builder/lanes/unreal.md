# Lane: unreal

Last updated: 2026-12-10 (session 15: the -Quick on f060dfb PASS, 9.8 min, #131 QUICK-VERIFIED; #128's far wood)
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/` (build_headless, check_plan, cameras, shots_report, glbs, experiment, compare_shots,
pick_cameras, settle_report); `pipeline/vuckfield/surround.py` (#17) and `pipeline/tests/test_unreal_contract.py`.
Runs the Unreal check for every lane: the only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- **Main is verified up to b1741ff** (full, 2026-12-10 14:42-15:37) and **quick-verified up to f060dfb** (18:59-19:09:
  #131, #125, D108.7). **The -Full is due by 14:42 on 2026-12-11**: it walks the budletts join's world walk
  (ringles-cross-to-five-ash-down) and shoots `b32-east-edge` (#139); a -Quick per batch at the coordinator's call.
- Every region has a D108.7 record from this run, and `build\textures` holds #125's 108 maps (26.8 MB), so the
  next check's pipeline step rebuilds only what later pushes make stale, with the maps already made.
- Check tiers (D89). Message the coordinator before launching; run it as a background PowerShell command with a
  7,200,000 ms timeout: `Push-Location <worktree>; & <worktree>\unreal\Scripts\build_headless.ps1 -Quick *>&1 |
  Tee-Object -FilePath <worktree>\unreal\Saved\Vuckfield\run-<sha>.log; Pop-Location`. Follow the log with Monitor
  (`tail -F | grep --line-buffered`), and wait in the foreground with `waitfor.py LOG REGEX SECONDS`. Time the
  phases from the editor log's VUCKFIELD markers with `phases.py`. Both scripts are in the scratchpad's
  `unreal-s15\`, used by four runs now: make them `Scripts\` when next touched. List the PC's Python jobs before
  launching.
  - Tier 1, every push: `test_unreal_contract.py` (skips a region whose build `inputs.stale()` calls stale).
  - Tier 2, per batch: `build_headless.ps1 -Quick`: world level only, viewpoints near the change, 150 m smoke walk;
    recorded QUICK-VERIFIED. 9.8 min on f060dfb: pipeline 7.7 (11 regions rebuilt; town-centre's 428 s is the whole
    critical path), world 0.3, shots 1.0, afters 0.3, smoke walk 0.2.
  - Tier 3, daily (coordinator's call; at least every 24 h; whenever `unreal/` changes): `-Full`. 55.4 min on b1741ff:
    pipeline 14.8, levels + world 6.6, shots 12.5, afters 0.5, walks 20.9; `reports\full-<sha>\` against `baseline-full\`.
  - Both start the editor BEFORE the pipeline: befores of due camera files on the old world level, imports as regions
    finish (`ready\`), then `go.json`. After: `pairs\<file>-<sha>\` with a diff % and stub captions.txt: fill them in.
  - `imports: N imported, M reused` is a byte check: glbs are filed by SHA-1, all images embedded. For a change meant
    to draw nothing new, read it before the diff.
  - The diff compares at quarter size; a view changed past 1.0 % of pixels. Keep 1.0 % for now (#128). Shots of
    the same bytes differ between sessions by up to 1.06 %: hempstead--aerial's far wood has two states (#128).
  - A flagged region view: read it against its world twin (the region level lacks neighbours' crowns and land).
- Camera files: `world-builder\cameras\<issue>-<slug>.json`, committed with the change; format in `cameras.py`'s
  docstring. Check one: `python -I unreal\Scripts\cameras.py check <file>`. Done: `Saved\Vuckfield\cameras_done.json`.
- If the script's parent dies before go.json the editor calls the run off itself; after it, the editor runs on: wait
  for it to exit, then `check_plan.py record`, `shots_report.py cameras --sha <sha>` and the diff by hand.
- Pushing docs only (STATE, this file): pytest with VUCKFIELD_TEST_BUILD=0 (12 min) and check.py; never rebuild build/
  to push. No full pytest during a check. Never pipe a gate. Scripts through the Write tool.

## Done this session (15)
- The `-Quick` on f060dfb (buildings' #131 1421cc6 + 47aef67, textures' #125, the coordinator's D108.7): **PASS,
  QUICK-VERIFIED**, 9.8 min (16.3 last). Recorded in STATE and `unreal-checks.md`. The pipeline took 7.7 min (14.0):
  region seconds 0.51x, the seven builds that started after the texture cache was made 2.0-5.7x faster.
- #131 QUICK-VERIFIED: `pairs\131-walled-doors-f060dfb\` captioned (01 the east wall's door, landing and step, and
  window are back; 02 a window where #91's door was). Both read as meant. Comment on #131.
- #125 and D108.7 changed nothing drawn: 1 glb imported again, 210 reused. `32-budletts-join` was shot again (#139);
  its afters match 0e3a9b7's within 0.67 %.
- #128: the one flagged view (hempstead--aerial, 1.06 %) is the far wood flipping between two states across sessions
  (`experiments\noise-128-far-wood\`); comment on #128 with the experiment. Two lessons (Unreal section).

## Done earlier (sessions 4-14; detail in this file at d51b10a, 0eb56c7, 1207d0c, 0123eb0, 57f7ea9, cb78787, 7efcd7b)
- Session 14: the -Quick on 0e3a9b7 PASS (16.3 min; pairs 127-tarmac, 32-budletts-join); #138, #139 opened; #128
  corrected. Session 13: the -Full on b1741ff PASS (55.4 min); #121, #122 closed; #128 measured; #136 opened.
- Checks PASS from 20cd5dd to f060dfb. Tiers (D89), full-precision UVs (D90), pick_cameras.py, experiment.ps1, #16,
  #38 (D55), #33, D57, #29 (D36), the map check, cameras.py, #121 (D121.1/2), #122 (D122.1), town-centre profiled.

## Next
1. **The -Full by 14:42 on 2026-12-11**, at the coordinator's call. It walks budletts' world walk
   ringles-cross-to-five-ash-down. `b32-east-edge` will be dropped again until #139 is fixed (prestart resolves it
   on the old world): say so in the record.
2. #139 (re-resolve prestart's dropped cameras after the pipeline), then #138 (the colour check per mesh). Both
   change `unreal/`, so a -Full checks them.
3. #128: one experiment session at the coordinator's call. Shoot hempstead--aerial and the 42 world views as now,
   then with texture streaming forced (`r.Streaming.FullyLoadUsedTextures 1` or a larger pool), then with exposure
   fixed (`experiment.py` `cvar:`). Compare against the two far-wood states. Then #136 (a wooded region level
   measured; REGION_SETTLE to 0.5 + 0.5 s).
4. Then the walks (20.9 min, a full's biggest phase); town-centre's build (428 s, the quick's whole pipeline
   critical path; #124). #54, #62.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
- #54: woods and fields past the edge (the surround now shows its texture).
- #62: does the black past a region level's edge matter (check levels only)?
- #118: `origin/wip/unreal-normals` (unmerged, old) stays until the owner answers about old wip branches.
