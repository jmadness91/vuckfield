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
