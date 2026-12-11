# Retros

One entry per coordinator pause, newest first (D108.4): what went well, what slowed us with numbers, which lessons
repeated and where they were promoted, what is proposed. The process log behind each is in that session's scratchpad.

## 2026-12-10, coordinator session 1 (10:21-~19:30): framework batch #108, four lanes, 2 checks

**Delivered.** Framework (#108, D108.1-D108.8): decision IDs by issue, a push queue, `build changed` with per-region
records, STATE restructure and owner-ask issues (#109-#120, #132), the coordinate skill and lane agents, a shared
mutation tool, the code part by syntax tree. Lanes, 14 sessions:
- town (16, 17, 18): #89 #90 judged and closed; Budletts defined (D32.1), joined (D32.2); #101 + #137 parked on
  `wip/town-101` (reviewed, gated, waits for its queue turn).
- buildings (14, 15, 16): #81's real-data test; #105 (D105.1, 805 doors); #96 closed; #41 (D41.1); #124 (roof fit
  1.47x, byte-identical); #133; #131 (D131.1).
- textures (6, 7, 8): #123 (unblocked Budletts); #107 (D107.1, woods' floor); #127 step 1 (D127.1, asphalt); #135
  narrowed; #125 (D125.1: texture maps cached in build/textures; 11 regions 10.2 -> 6.7 min warm, ~10 CPU-min less;
  a fresh process makes the 108 maps in 65.8 s, reads them in 0.6 s).
- unreal (12, 13, 14): #121 (settle; D121.1/2), #122 (check rebuilds only stale regions); the town-centre profile
  (-> #124, #125); #128 measured and corrected; two checks.
Checks: -Full b1741ff PASS, 55.4 min (60.9 the day before); -Quick 0e3a9b7 PASS, 16.3 min (16.7); the pause's
-Quick f060dfb PASS, 9.8 min (pipeline 7.7: 11 regions in 7.2 min, the first run with #125's map cache and D108.7's
records; region build-seconds 1,530 against 2,987). town-centre (428 s) is now the whole critical path of a quick.

**Went well.**
- No decision-number clash in the lanes' 10 new decisions on main (D32.1-D131.1) and the coordinator's 8 (D108.1-8);
  no pipeline push onto an untested base: the queue carried 9 pipeline pushes.
- Every pipeline change had a review that found something: #108 FAIL then notes, #32 FAIL, #123 FAIL, #127 FAIL,
  #105/#81/#124/#131/#121 notes; mutation checks moved from "6 hand runners, 2 testing the wrong copy" to one tool.
- Relays reached running lanes at their next tool call; no lane stopped to wait for one.
- Measured speed-ups landed the same day: shots 16.7 -> 12.5 min a full, afters 3.3 -> 0.5, roof fit 1.47x.

**What slowed us (numbers).**
- A -Full holds the PC ~55 min, and the lanes' gates stop: buildings lost ~75 min (rebuilds at --jobs 1), town ~25
  min of stopped work, textures 22 min to a 20-min slot.
- Push-queue waits: textures 25, 31 and 13 min, town 39 and 15 min (then #101 parked: no turn before the pause); a
  turn under load is 25-40 min (rebuild ~14, full pytest 11-19 min with four lanes against 9 alone). Three gate
  pre-builds were stopped when another pipeline push landed first (4-20 min each).
- Rebuilds for words: #107 rebuilt every region four times (11-13 min each) for review edits, many of them comments
  (-> D108.7).
- Review rounds: 15 rounds over 11 changes, 10-45 min each plus fixes.
- Blocked: town 80 min on #123 (another lane's crash on a new region's shape); worked around locally.
- Docs-only gate: the full pytest with building off took 11-20 min, 4 times across two unreal sessions (the biggest
  cost of a check's paperwork).
- Coordinator slips: my clock estimates ran 35 min fast; one contradiction in a brief (5 min); a flat 0.1 % revert
  trigger gave up 7.5 min a full to river noise (D121.2); seeding builds with `cp -r` hid a stale surround (#129);
  my scratch folder was wiped by a name clash; two heredocs ate backslashes (lane agents, lane_agents.py).
- Context: lanes handed off at 1 h 40 min to 4 h 15 min; none ran out of context; the coordinator ran ~9 h.

**Lessons that repeated, and where they went.**
- Mutation runners written by hand (6+, two tested the wrong copy) -> `world-builder/mutate.py` (D108.6).
- Agents' scratch files collided in the shared scratchpad -> per-lane folders in every brief and agent (D108.6).
- Pre-built gates went stale when another pipeline push landed (3 lanes); pytest re-run after a rebase under it (3
  lanes); photos-off `git archive` baselines (3rd time) -> the lane agents' common block (D108.8).
- Warn-by-hand relays (3) -> "the rule follows the editor" + warn only before checks (coordinate skill).
- A region's bbox off the surround's grid found at its join -> add-region skill (D108.8).
- Union merge kept a rewritten decision twice -> record-decision skill (D108.8).
- Backslashes eaten (6+ times, twice by the coordinator) -> check.py's control-character guard caught the damage in
  files; the rule (Write tool) stands; heredocs are still the cause each time.

**Proposed, not made (the owner's call).**
1. Docs-only pushes gate on `check.py` and `pytest tests/test_pipeline.py tests/test_inputs.py` (seconds), not the
   full suite with building off (12-20 min); CI runs the full suite on every push anyway. Edits: CLAUDE.md "Checks"
   item 1, the handoff skill step 4, `world-builder/lane_agents_common.md`.
2. Let lanes build at --jobs 2 and run the full pytest once a check's pipeline step has ended (the editor's shots and
   walks are mostly GPU); measure the next -Full's Unreal phase with that load and keep it if it grows < 10 %. Edit:
   the common block's "Shared PC" line, D89 note.
3. Call the daily -Full at a pause (end of a session, or before lanes start), not mid-day: it would have saved the
   ~100 lane-minutes above. Edit: coordinate skill "Schedule the PC".

## 2026-12-11, coordinator session 2 (00:21-08:40): eleven lane sessions overnight, 3 checks, #127's paving landed

**Delivered.** 7 pipeline pushes on main, each reviewed, gated through the queue and measured on all 11 regions
against main's build; main is **verified (full) up to 18ef948**.
- town (19, 20): #101 + #137 (D101.1, bea8291: pavements round the outside of bends, 65 fills, +55 m^2); #127 step 2's
  split (D127.2, cb9505d: `Streets.paved_by`, footway / flags / path, and ~50 m of pavement skirt main had lost);
  #142 (D142.1, aab1252: 86 strips -> 5). Opened #140, #142-#145.
- buildings (17, 18, 19): #59 (D59.1, fa6d41a..dd94cef: six ridgewood 2020 shells read by the scaffold the laser saw
  through; `point_tops_2020.tif`, a new data product; CI seed republished); D59.2 (2eb6607..e4192e0: Sawmill Close's
  two houses over pre-2020 sheds); #59 closed; #41 parked on wip/buildings-41 (review FAIL: the Oast House's kiln).
  Opened owner-ask #141.
- textures (9, 10): #106 (D106.1, 045b912: shared gables' courses from the ridge; party walls in step 65.4 -> 99.5 %);
  #127 step 2's materials (D127.3, dffcd9a: asphalt footways, 450 mm flags by shops, gravel paths, a drawn precast
  kerb; roads.glb +38.6 MB, +33.8 %).
- unreal (16, 17, 18): #139, #138, #136 (D136.1) closed; the stream-128 diagnostic (texture streaming ruled out as
  #128's cause); pick_cameras for the new materials; #146 (new bytes read in the run log).
- coordinator: D108.9 (below).
Checks, all PASS: -Full 8c759dc 45.4 min (pipeline 0.6: nothing stale under D108.7's records); -Quick 07b7e03 14.2
(#101); -Quick 73a3168 18.6 (#59, #106, #127 split; #139/#138 first run); the pause's -Full 18ef948 55.8 (pipeline
10.7, levels + world 17.8 against 10.2 (not yet split), shots 4.0 against 12.6 (D136.1), walks 21.9). Experiments
rode check slots (#128 5 min, #136 3.5 min). Owner pairs sent for budletts, #101, #59, #106, #127, #142, D59.2.

**Went well.**
- The daily -Full called first (00:24), before any lane built: 0.6 min of pipeline. The pause's -Full ran alone.
- No red main, no rebuild under a running check, no lost work; 7 pipeline pushes through the queue in order.
- Reviews earned their time: town's pieces overlapping (r1) and a collapsed face (r2, which also found 50 m of skirt
  main had lost); #106's first rule cost unshared roofs (85 % of eave length) their eave course; #138's issue's own
  case untested; the unreal batch's generator waits never driven; #146 reading another run's plan; #41's row step.
- The cross-lane #127 split went design -> answers -> split -> strips -> materials in four pushes in one night, each
  reviewed from the other lane's side; the kerb's clamp held in Unreal first time.
- D136.1 cut a full's region shots from 11.6 to 3.0 min, measured within each view's own noise first.

**What slowed us (numbers).**
- Heavy work into a check's launch, 2 more times (3 in all): town's pytest 01:41 and textures' preview build 03:24
  ran through the 01:50 and 03:32 quicks' pipeline steps (11.2 and 13.1 min against 7.7; town-centre 640, 741 s vs 428).
- Queue: town held a turn 60 min through the 00:24 full (it joined at the full's start, at my word: build at --jobs 1
  29.5 min, pytest waiting for the editor); textures waited 53 min (01:47-02:40), buildings 22, town 35.
- Review rounds: 17 over 10 changes, 6 FAILs (town #127 x2, unreal #138, the unreal batch, #146, buildings #41);
  20-85 min per change. Causes: measuring a subset of the rules; tests that never drive what they guard or skip a
  tier; a rule checked on one outline, not its row (D49 again).
- Docs-only gates: 10 runs of the full pytest with building off, 6.8-14.6 min each (~120 lane-minutes); one failed
  only on a lane file's line count (check.py: 1 s); one lane skipped it on judgment, one folded it into a gated push.
- Slips: a heredoc and a sed ate backslashes in reviewer briefs (2 + 3 min); stacked waiters (textures 8, then 3);
  expired Monitors left watcher shells running; union merge doubled D59.2's heading; stale baselines (buildings 7 min,
  a reviewer 13 min); a preview built in the worktree (textures 14 min); render_glb's --camera read in the first
  --region's frame (textures, buildings: 600 m off).
- A phantom defect: a crack measure read a T-junction as a 4.3 cm gap; town wrote a camera, decision and issue round
  it (~25 min).
- Context: lanes handed off at 1 h 30 to 3 h 10; two for context (buildings 18 at ~1 h 40, unreal 16 at 2 h 10); none
  lost work. The coordinator's context was summarised three times; log lines 00:31-02:35 were rebuilt from reports and
  git; four log times came from a lane's own clock, 15 min fast (now: stamp from `date`).
- Owner: no answers this session (overnight); 21 owner asks open (+#141).

**Lessons that repeated, and where they went (D108.9).**
- Heavy work started minutes before a check (3) -> a named launch time: the lane agents' common block, the coordinate
  skill; lessons Promoted 12.
- Union merge doubling an edited decision (2); a lane file over its limit failing a pytest -> check.py first, after
  every rebase and before any pytest: the common block; Promoted 13.
- Stacked waiters (2 lanes) -> one background waiter and Monitor; backslashes through sed and heredocs (again) -> the
  common block; Promoted 14.
- Stale or partial baselines (buildings 12-08 and today; town's subset) -> the common block's baseline line.
- Mutating unreal/ code by a hand-staged copy (unreal 16, 17) -> mutate.py copies unreal/ code (tested).
- Tests that skip a tier (#139, #146) or never drive the issue's case (#138, the batch) -> the reviewer agent's
  mutation step.
- The byte read on a full re-import (3rd) -> #146, a run-log line (the unreal lane's own rule).
- A queue turn taken at a -Full's start; short experiments folded into check slots; owner answers read by text ->
  the coordinate skill.
- Seen once, logged: new data in the shared cache before the code that reads it lands (buildings' point tops); the
  lane agent types came back when lane_agents.py rewrote the files mid-session (D108.8 says they vanish).

**Proposed, not made (the owner's call).**
1-3. From 2026-12-10, still open: (1) docs-only pushes gate on check.py + `tests/test_pipeline.py tests/test_inputs.py`
   (today: 10 full runs, ~120 lane-minutes); (2) --jobs 2 and the full pytest once a check's pipeline step has ended;
   (3) the daily -Full at a pause or before lanes start (practised today at both ends).
4. Cross-lane questions on an issue (#127 took 4 relays by hand): a brief lists "issues to watch" and a lane reads new
   comments there before each step. Edit: the common block's Decisions line and the coordinate skill's brief template.
5. `render_glb.py` refuses world-level `--camera` strings with several `--region`s (two lanes rendered 600 m off).
   Edit: pipeline/tools/render_glb.py, by the textures or buildings lane.
