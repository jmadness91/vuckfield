# Retros

One entry per coordinator pause, oldest first (D108.4): what went well, what slowed us with numbers, which lessons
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

## 2026-12-13, coordinator session 3 (12:43-23:00): the owner's direction (D22.1), M6 started, the river in, 4 checks

**Delivered.** Pipeline pushes on main, each reviewed and gated through the queue:
- town (21-25): #147 (D147.1, f923385: High Street shops' paving, +1,797 m^2), #97 (D97.1, d16f957: buried paving
  29.3 -> 0 m^2 in hempstead), #143 (d7aadbb: outline edges keep their skirt), #145 (D145.1, 9f90dca: slits 3.5 km
  -> 0.71 km), #156 step 2 (D156.2, 0aaa571: every water vertex carries its flow in COLOR_0). #158 hedges planned
  (volumes from the 2020 point cloud's vegetation classes) and parked. Opened #148, #150, #164-#167.
- textures (11-14): #127 step 3 (D127.4, 621f7a8: flags along the kerb), step 4 (D127.5, 0446547: centre and
  give-way lines on the tarmac's own triangles). #158 step 1 (photo leaf cards) held back after its preview: conifers
  better, broadleaves worse; parked on wip/textures-158.
- buildings (20-22): #41 (D41.2/D41.3, 44e9bc0: the Oast House kiln), #148 (D148.1, d48cd65: 34 businesses get
  shopfronts, 21 shops a door). #157 (parked cars, cars.json; D157.1 drafted): parked on wip/buildings-157 after
  its own review's FAIL (fixed, 59/59 mutants) and town's review FAIL (#157 7680668177); nursery-lane places 12 cars on
  9 drives, 3 at the kerb and 22 in Highlands Car Park.
- unreal (19-23): #155 (D155.2, 480bec2: every Content folder but Python/ git-ignored for UE-only packs), #156's
  Single Layer Water spike (D156.1) and M_Water (D156.3), #159's PCG grass prototype (8c51cdd, 6a1cb39), #128 found
  (the editor viewport's screen percentage; D128.1 pin) and #149 (D149.1, prune stale imports on disk), landed
  together at the pause (334731f, 6ca40b8, 2b2437b); #128, #149 closed.
- coordinator: the uproject names UE 5.8 (28c77ba); D108.10 (9223d56; retro proposals 1, 3 and 4); the owner's
  direction (c1045e6): D22.1 (a zombie survival game in the real Uckfield; the player drives), D155.1 (free UE-only
  art allowed, never committed), D160.1 (unbranded right-hand-drive cars), roadmap M6 the lived-in look / M7 drive /
  M8+ the game, the research report in memory/research/, issues #155-#162.
Checks, all PASS: -Full 9223d56 37.5 min (pipeline 0.9, levels + world 10.1, shots 4.0, walks 21.9; #146 closed);
-Quick 31b95c1 17.6 (#147, #97, #127 s3, #41; #41 closed); -Quick e29ad25 17.8 (#143, #145, #127 s4, #148; #148
closed); the pause's -Full 2b2437b 36.4 min (pipeline 0.5, levels + world 9.6, shots 4.0, walks 21.9; #149 pruned
54 folders, 2,157 MB, in 1.7 s; the pin's log line seen; M_Water in all 8 flowing regions; 7 of 144 views >1 %, each
explained: M_Water, D97.1, D127.5, D148.1, D147.1). **Main verified up to 2b2437b.** Experiments: screenpct-128 3 min
(#128 found), slw-156 10 min, pcg-159 + 159b 2 x 3.5 min, water-156 + 156b ~8 min. Owner shots sent: 17 (pairs from
the quicks and the full, #128, the research report, the SLW sheet, PCG grass, #158's preview and redo, M_Water).

**Went well.**
- The owner's direction turned into decisions, issues and a roadmap 14 min after the answers (17:05-17:19), and into
  working Unreal proof within hours: Single Layer Water on SM5 (10 min run), PCG grass (2 runs, 7 min), M_Water
  (~25 min), each from a research recommendation.
- The issue route for lane-to-lane questions (D108.10) carried #127 (town and textures, 13:55 and 14:47), #156 and
  #157 without relays by me. It missed twice: textures missed unreal's #156 answer (posted while it worked), and
  town s24 handed off before acking textures' #158 line.
- The docs-only gate (D108.10) cut a docs push from 7-15 min to 66-92 s.
- Textures held back a look regression rather than pushing it; the preview took 10 s in a GPU slot.
- The pause: three lanes parked in ~25 min with nothing running; unreal's trial land in a scratch worktree found the
  one conflict and its fix before the real land; the full ran alone in 36.4 min and closed #128 (open since 12-08)
  and #149.
- No red main, no rebuild under a running check, no lost work.

**What slowed us (numbers).**
- Looks found late, twice: town's #143 kerb regression ~38 min after a preview would have shown it; textures' #158
  broadleaf plates after ~2 h of tests, review (FAIL, 45 + 40 min) and mutation runs (17.5 + 7.9 min).
- Review rounds: FAILs on #149 r1 (a menu-built level), the #128 pin (an untested streamed path; 27 + 40 min),
  #127 s4 r1 (tests: 19/31 mutants survived), #148 x2 (~1.5 h, 3 rebuilds of 11 min), #158 (10 findings; the seam
  test failed only with the leaf sets in the cache).
- Queue waits: textures 21, buildings 24 and 45 min; town held a turn 30 min analysing after its gate build.
- Gates: full pytest 14-19 min with lanes loaded; 13.2 min on a quiet PC with its real-data tests (2088 tests), 7.3
  with VUCKFIELD_TEST_BUILD=0 (1574): the "~7 min" in briefs is the latter. A pipeline gate 24-28 min (build 10 +
  pytest 16).
- Heavy jobs into a check's launch, twice more (5 in all): 16:30 (town's pytest, buildings' build: town-centre
  806 s vs 741) and 20:05 (textures' mutate + pytest; smaller after lanes were asked to confirm).
- Runs that end unseen: town s24's first run ended in plain text (~5 min to find); two lanes' reviewers reported to
  me after their lane had stopped (relayed by hand).
- Idle waiting: a lane waiting on a check or a review is forced to hand back each turn (~25 min of context).
- Experiments with hidden caps: #159 run 1 measured neither density nor cost (the sampler's 50 cm extent, the
  editor's 120 fps); M_Water run 1 built no material (a shadowed module name, a node's pin names): ~6 min each.
- mutate.py copies have no build/ (unreal 3 times, 1-3.5 min each) and copy 285 MB of cache per mutant (buildings).
- Slips: `gh issue comment --edit-last` overwrote textures' comment (the GitHub user is shared; restored in 22 s);
  `gh issue view --comments --json` (3 lanes, 3+ times); `python -c` with a path (textures, twice); I double-booked
  the GPU (unreal 20:58, textures 21:06; caught before either launched); I told the pause's full to expect nearly
  every view flagged by #128's pin without checking the premise (the baseline was itself sharp: 7 flags, none the
  pin; 10 s of sharpness.py would have said so); a `#156` commit subject stripped by cherry-pick (~2 min).
- Refused by the permission system, not retried: wip branch deletes and two force-pushes (waiting on #118).
- Context: 17 lane sessions (town 21-25, textures 11-14, buildings 20-22, unreal 19-23), 0.5-3.6 h each; three
  compacted once (town 23, 24, unreal 19); four ended near 300-360k tokens (textures 13, buildings 22, unreal 22,
  town 23). None lost work. The coordinator's context was summarised once (~20:47).
- Owner: answered the uproject prompt, the retro proposals, the foliage/water/cars direction (14 min dialog) and the
  water's murk (~70 min after the sheet). 22 owner asks open (#162 added).

**Lessons that repeated, and where they went (D108.11; lessons.md Promoted 15-19).**
- Looks found after tests and review (town #143, textures #158) -> "Look first" in the common block: render the drawn
  object from the distances it is seen at before tests or review. Textures s14's CPU ray-caster of single crowns
  judged two redos with no GPU slot (on wip/textures-158-scripts).
- A review failed on what the quick tier catches (buildings' fixture, textures' seam test with the sets in the cache)
  -> the common block: check.py and the quick tier on the change as it will land, before review.
- Measure a planned input before coding a rule on it (12-09, today) -> the common block.
- `--edit-last` on a shared GitHub user; `gh issue view --comments --json` -> the common block.
- Reports that never arrive (plain text) and reviewers' verdicts arriving after their lane stopped (3) -> the common
  block's report line; the coordinate skill (save and relay a verdict at once; a fresh lane's brief names the acks
  and reviews it owes, since the issue route misses across a handoff, twice today).
- Heavy jobs into a launch (5 in all) -> lanes confirm in their report (common block, coordinate skill).
- mutate.py's missing build/ (3) and per-mutant cache copy -> #164 (comment), with its timeout.
- Also: textures owns flags.py and markings.py (lane_agents.py); the docs gate's time corrected to ~70-90 s.
- Seen once, logged: review a git-archive copy of the cited sha, never the live worktree (a 10.4 min run spoiled);
  experiments' hidden caps (#159); new editor-side code under the fake unreal first (M_Water); a new file in the
  shared data/cache is an input change for every lane (copy it in just before your gate); I double-booked the GPU.

**Proposed, not made (the owner's call).**
1. The docs-only gate deselects `test_textures_tile_seamlessly` (54 of its ~78 s; textures' photo seam test; a docs
   push cannot change a texture, and CI runs it on every push). About 20 docs pushes a day: ~18 lane-minutes.
   Edit: CLAUDE.md "Checks" item 1, the handoff skill step 4, the common block (`--deselect
   tests/test_textures.py::test_textures_tile_seamlessly`).
2. A fifth lane when M7 (drive) starts: the unreal lane ran 5 sessions today and carried #155, #156's spike and
   M_Water, #159, #128/#149 and every check, and was each lane's last dependency. Split it into `unreal` (importer,
   materials, checks) and `game` (vehicle, player, PCG, later the game itself), the editor shared by slots as Blender
   is now. Cost: one more session at a time; the one-editor rule still serialises their runs.
3-4. From 2026-12-10, still open: (2) --jobs 2 and the full pytest once a check's pipeline step has ended; (5)
   render_glb.py refuses world-level --camera strings with several --region.

## 2026-12-14, coordinator session 3b (02:03-11:45): three sessions a lane, #168's testing tools, M6 drawn

**Delivered.** The owner approved the 12-13 retro's four proposals (D108.12) and asked for #168; each lane then ran
three sessions (town 26-28, buildings 23-25, textures 15-17, unreal 24-26, and 27 for the pause's check), 11
pipeline pushes (47 commits on main in all), each reviewed and gated through the queue. One -Quick (f9847c4, PASS)
and the pause's -Full: FAIL on 7fada0e (#175), fixed and PASS on 5a70592 (39.9 min); main verified up to 5a70592.
- unreal: #168 (D168.1, 6a5f2db): the position overlay (F6), the view copied as camera entries (F7), the travel list
  (Tab) and `py vf.py`, never in a cooked game; D168.2 (41d8219) stamps each level with its commit; D108.12's step
  record in build_headless.ps1 (a2c9a34, d72e8ff); hedges solid in the sight test, TileM from the manifest, the map
  check for a normal-only material, the flow tests' stale-build guard (be18542..2f324e3); #157's car stand-ins
  (D157.4, e8f84b3); #175, materials built in Python emptied before a rebuild (5a70592).
- textures: #158 step 1, photographed leaves in clumps (D158.1, 302ce38); #156 step 3, T_water_N (D156.4, 31f65af);
  #159, the grass channel TEXCOORD_1 (D159.1, 10a17d5).
- town: #158 hedges from the 2020 survey's low vegetation (D158.2, da718b9), one mesh a 500 m tile (D158.3,
  d575116: their import 141 s against 747); #157 drives as private ground (D157.2, 8fa15a1); trees' context in
  trees.json and `Streets.drawn_near` (D158.4, feffef9).
- buildings: #157 cars.json (D157.1, c1f122e) and its wheel plane (D157.3, af55dac); render_glb `--camera-level`
  (9ba04ff); #153 storeys over the bare sill (D153.1, 76cdee3); #157 junction mouths read off the drawn
  carriageway (D157.5, f8d9069).
- coordinator: D108.12 (b9248b8) and D108.13 (327f5b8, this retro's promotions); pushq.py's check line fixed
  twice from unreal's reviewer and tested (95f1df1, 4a529f4: tests/test_pushq.py, 19 tests, 8/8 mutants); only the
  push turn's holder at --jobs 2 beside a check's Unreal step (c66e3d2); #176 opened for the editor's SM6 warning.

**Went well.**
- The owner's #168 went from request to reviewed, live-tested tools on main in ~2 h (02:16-04:20: an experiment
  ran 40 checks in 14 s), and its "build unknown" follow-up in the next session.
- Questions between lanes went on issues and were answered there: unreal's map check for textures' normal-only
  water (#156), hedges as solid for cameras (#158), the cars' columns and signs (#157), #159's ray filter. I relayed
  each once at most; no relay by hand repeated three times.
- The docs gate: 21-23 s (was ~78). The standing Blender slot: no GPU round trips all session.
- Lanes used waits: unreal wrote D168.2 in an archive copy during its own gate (~15 min won); textures drafted #159
  while blocked on unreal (~45 min) and #171 while queued (34 min).
- One -Quick carried three visual changes and the tools' first selftest (36 checks).

**What slowed us (numbers).**
- Gates: `build changed` of all 11 regions 9.8-18.1 min and the full pytest 15.5-17.8 min under load, ~28-33 min a
  pipeline push. Two new shared cache files (LeafSet024/019 at 03:26, veg_tops at 05:29) and nearly every pipeline
  push rebuilt all 11 in every lane.
- Reviews that failed on what a full build shows: town's hedges (its tests ran on 3 of 11 regions, 1 of 20 seam
  pairs), textures' #159 (2 regions; the reviewer's 11-region build took 25 min) and #156 (its own built test never
  run: trimesh writes 1 - v); buildings' #157 (a model of town's fillet tested on its own shapes, 2 rounds, ~60 min of
  fixes) and D157.5 (a far-kerb extension in neither the decision nor a test: ~60 min of fixes, ~20 of re-review);
  unreal's stand-ins (three defects measurable first: tyres, crests, walks; ~30 min of fixes); D108.12's ps1 test
  (CI's Linux pwsh).
- Decision IDs taken twice under one issue: D158.1 (textures/town), D157.2 (town/buildings: ~10 min renaming, 3
  mutants rerun) and D157.4 waiting ~30 min on D157.3 (decisions.py fails on a gap).
- Commit subjects starting `#` stripped by git's editor: buildings (rebase), town (rebase --continue), after unreal on
  12-13: ~5 min each.
- A union merge doubled a decision's heading at rebase: town (D158.1), textures (D159.1), ~3-5 min each (check.py
  caught both).
- Heavy jobs into the 06:20 launch, the 6th and 7th times: town's reviewer's full pytest (started 06:05, before the
  warning reached the lane: the reviewer call held it 22.8 min), textures' builds at 06:17-06:18 and a stray build from
  pytest in an archive copy without VUCKFIELD_TEST_BUILD=0. The launch waited 13 min for buildings' build to end.
- The pause's -Full failed on unreal's own importer (#175: UE 5.8's `delete_all_material_expressions` leaves about
  half the nodes, so M_Water kept two outputs; it passed on 2b2437b by node order): ~85 min wall (46.3 + 39.9), the
  fix and its review inside the failed run's walks. Its Unreal step, lanes parked: 39.4 min against 35.6 (44 more
  glbs; walks 21.9 both), so D108.12's line is 43.3 min, tried under load at the next session's start.
- The -Quick: 34.5 min against 17.8. Hedges' 820 meshes took ~14 of 27 import minutes (fixed by D158.3); two lanes at
  --jobs 2 in its Unreal step held the CPU at 100 % (the cap, c66e3d2).
- Queue waits: town ~45 min behind buildings, textures 34 min behind town; textures ~45 min on unreal's map check.
- A checkout's stale build/ failed the importer-flow tests twice (unreal ~7 min, me): guarded in 2f324e3.
- My slips: I pushed 95f1df1 in the same command that printed its gate's 4 failures (environmental, but unread: the
  background run's exit was echo's); pushq.py's new check logic went out untested and unreal's reviewer found three
  holes in two rounds; I logged estimated times twice and corrected them.
- Context: 12 lane sessions, 1.2-3.5 h each; two compacted once (unreal 26, textures 17); I handed two over on
  context (textures 15 at 318k, unreal 25 at 364k) and a fresh unreal session ran the check.
- Owner: answered the proposals and #168 at 02:03; at the pause had three merged or parked wip branches deleted
  (buildings-junctions, -junctions2, -157) and reported the editor's SM6 notification (#176); open from today: the hedges' look from the air (#158), #153's
  short storeys and unmatched semis, trying #168, the river's speeds and the ponds' pulse (#156).

**Lessons that repeated, and where they went (D108.13).**
- `#` subjects (three times): the common block gives `git -c core.commentChar=';'` / `--cleanup=verbatim`
  (Promoted 10).
- `VUCKFIELD_TEST_BUILD` both ways (town's gate without the contract tests, textures' stray build): the Tests line
  (Promoted 20).
- A change that reaches every region, built on all 11 before review (three reviews): "Before asking for review"
  (Promoted 21).
- Squash before the last rebase, onto a named sha (two doubled headings): "Gate once" (Promoted 22).
- Decision IDs under a shared issue (twice): claim on the issue, grep WIP branches (Promoted 23).
- Heavy jobs into a launch (now seven): warn 15 min ahead, a reviewer inherits the launch time, the holder-only
  `--jobs 2` (Promoted 12; the coordinate skill).
- My own: a background gate's summary line read in its own step (Promoted 6); no message to a lane or reviewer
  waiting on its own background work (three today; Promoted 19); new framework logic tested in the same push.
- Pruned: none superseded this time; the hedge import cost is fixed in code (D158.3), not a rule.

**Proposed, not made (the owner's call).**
1. **Tools that refuse heavy work near a launch.** `pushq.py check soon --at HH:MM`, set by the coordinator with its
   warning; from then until `check end`, `vuckfield build` refuses `--jobs` over 1 and the conftest refuses to build
   a region, except for the push turn's holder in the check's Unreal step. Why: seven overlaps despite the rule in
   the agent file, the brief and a named launch time, each 3-4 min on a check's pipeline step (and a 13-min wait to
   launch). Edits: pushq.py, the build command, `tests/conftest.py`, the coordinate skill; ~1 h of a lane plus review.
2. **Start M7 (drive, #160) next session, with the fifth lane `game` set up first** (D108.12): `new_lane.ps1 game`,
   lane_agents.py, STATE.md, CLAUDE.md's "Four lanes"; its first goals #160's vehicle and taking #168's tools over
   from unreal. The alternative: keep M6's looks (#156-#159) going until the owner has walked them.
3. **Reuse main's build instead of rebuilding it.** The lane that pushes a pipeline change has just built main as it
   lands; `build changed` in another worktree (and the check's pipeline step, 15.6 min this morning) would copy a
   region whose recorded `inputs.json` matches from a store under the common git dir, and build only what differs. A
   lane's own pipeline change still builds. Today nearly every pipeline push rebuilt all 11 regions in each worktree
   (9.8-18.1 min a time). Risk: #135 (one texture differed by a level from the same inputs): the contract tests still
   run on the copy. Edits: `pipeline/vuckfield/inputs.py` and the build command, by the town lane; ~2 h with tests.

## 2026-12-15, coordinator session 4 (11:42-18:20): two to three sessions a lane, D108.12 kept, the owner's target image

**Delivered.** Ten lane sessions (town 29-30, buildings 26-27, textures 18-20, unreal 28-30); eight changes to main
and a camera re-aim, each reviewed and, for the pipeline, gated through the queue. Three Unreal checks, all PASS: the
opening -Full on 7f5a5d2 (43.3 min, D108.12's trial under load), a -Quick on 3d87dc9 (14.6 min) and the pause's
-Full on 125c37f (40.2 min). Main is verified (full) up to 125c37f.
- unreal: #176, virtual shadow maps written off under SM5 (D176.1, 2048bfb; no view changed); #159's (b) slice, the
  grass graph's second ray (D159.3), with #185 (water solid to object queries alone and kept so through a load:
  `bUseDefaultCollision` copied BlockAll back at every register), M_Water built as Default Lit (#175's warnings 4 ->
  1) and the stand-ins' tyres at D157.6's wheel points (125c37f). Experiments: the pig-and-butcher smear is not
  hedges, leaf cards or distance fields.
- town: #174 drive tops (D174.1, ceb0809); #177 car parks as hard standing (D177.1, 3f618d2); #180, #184, #186 opened.
- buildings: #153's cameras re-aimed (a895c23); #157 D157.6 wheel points at the axles, a drive car whose floor
  would stand in the ground parks at the kerb (3203bdd); #183 (Maltmead Cottage's roof) parked on
  `wip/buildings-183` after a review FAIL; #178, #182, #183 opened.
- textures: #171 recreation grounds are the town (D171.1, e31c700); #159 D159.2 the grass's bare set as drawn
  (1baeba7); #172 drives in red clay herringbone pavers (D172.1, bfde685); #179 opened.
- coordinator: D108.14 (this retro's promotions).

**Went well.**
- D108.12's trial under load passed: the -Full's Unreal step took 42.8 min with town's whole #174 gate inside it
  (build 17.0 min at --jobs 2, pytest 19.9), against 39.4 and 39.7 clean; the load cost only the levels phase (+2.9
  min). Three gates (town #174 and #177, textures D159.2/#172) ran their pytest inside a check's Unreal step.
- No heavy job ran into a launch (seven overlaps on 12-10/14): nothing at 12:40, CPU 3 % at 15:35.
- Lanes prepared while queued: textures predicted its rebase conflicts from town's WIP diff (3 min to resolve);
  town built #177 before the 15:35 launch and ran its pytest after it.
- Questions between lanes went on issues (#157, #171, #172/#174, #177, #100, #159); five relays by hand, none
  of one kind three times.
- #185 was settled by 10 min of engine source and a 33-s save/load experiment instead of guessed profiles.

**What slowed us (numbers).**
- Review FAILs, 5 of 13 reviews, ~45-60 min each: unreal #176 (an ini key taken from the issue's text, deprecated in
  5.8); buildings D157.6 (the floor read on a 9 x 5 grid, every test crest on a grid node); town #177 (its built
  test failed on main at an early assert, hiding a numpy 2 crash and a wrong premise); unreal (b) (the terrain's UV
  index: the editor read `[2, 2, 1]` against two source readings); buildings #183 (a wider read reaches touching
  neighbours in rows; the measures were taken on the building itself). Buildings' session 27: ~3 h, nothing
  pushable.
- Gates: all 11 rebuilt 11.6-17.0 min, full pytest 18.0-22.5 min (15-16 on 12-14), ~30-37 min a pipeline push; a
  new photo set in the shared cache (PavingStones118, 15:07) left every worktree's build stale by data.
- Queue waits: textures 35 min and 42 min, buildings ~35 min, unreal ~17 min on D159.2 (decisions.py fails on a gap).
- The -Quick re-timed twice (14:45 -> 15:05 -> 15:35) by turns taken just before it; unreal idle ~60 min.
- Context: textures 18 and 19 compacted at ~365k (19 after an hour); unreal 29 371k; six of ten sessions past the
  brief's ~250k line.
- Lost tools: the earlier scratchpads were cleaned; buildings' `measure_stance.py` and five of unreal's analysis
  scripts were rewritten or lost (textures pushes its scripts and lost nothing).
- Archive copies without `unreal/`: town a 20-min pytest rerun and its reviewer 5 min; textures the same gap.
- Promoted rules broken again: heredocs, `python -c` and `sed -i` for code (unreal, four sessions running;
  textures), stacked waiters (textures), a scratch worktree's pytest building regions (buildings: 3 GB, 5 min),
  measures that could not see the defect (Promoted 1: textures #171's #179, buildings #183).
- My slips: `tasklist` under 30 Python jobs took over 2 min; I relayed a camera "MOVED" for 171/05 that
  captions.txt did not say. Buildings asked me to delete a stray file its own delete was refused for: left to the
  owner.
- Owner: the target image and the direction (15:3x) open at the pause, with #176's SM6 toast, the hedges' look
  (#158), #153's short storeys, and the 12-14 proposals.

**Lessons that repeated, and where they went (D108.14).**
- A threshold read on a grid rounds towards passing (#55, D157.6): Promoted 24, the reviewer, the common block.
- An engine setting or read-back settled in the installed editor before a test gates on it (#176, (b)): Promoted
  25, the reviewer.
- A new built test runs to its end on the change's build and fails on main at the defect's assert (#177; #156 on
  12-14): Promoted 21 extended, the common block, the reviewer.
- An archive copy that runs pytest is the whole tree (town, textures): Promoted 26.
- A tool a lane file names lives on a pushed branch (buildings, unreal): Promoted 27.
- A gate counted back from a named launch before `pushq.py join` (textures 19; the -Quick re-timed twice):
  Promoted 12 extended, the common block, the coordinate skill.
- Rejected: unreal's `pushq.py check shots` step (saves a check ~2.9 min, holds each queued lane ~15 min).

**Proposed, not made (the owner's call).**
1. **The direction, after the owner's target image** (#187): the High Street slice from the Maiden's Head towards
   the station, measured against the image from a camera at its viewpoint; buildings from a kit of parts placed by
   the pipeline (windows with reveals and glazing bars, sills, chimneys, gutters, dormers, bays, shopfronts with
   fascias); SM6 with Nanite, Lumen and virtual shadow maps (the PC's RTX 4070 Ti SUPER handles them; reverses D13
   and #176); the `game` lane now, its first milestone the image on foot (survivor, zombies, a weapon, "search
   vehicle", HUD, objective) before M7's driving; a switchable decay layer; overcast and wet as the look; town-wide
   precision work and new regions frozen until the slice reads like the image. Needs the owner's Fab packs (#155).
2. **Hooks for the rules text has not held:** a PreToolUse hook on Bash (`world-builder/hooks/guard.py`, registered
   in `.claude/settings.json`) refusing `git stash`, `sed -i` and `python -c` edits of code, a heredoc into a
   `.py`/`.ps1`, `gh issue comment --edit-last`, and a pytest under the scratchpad without
   `VUCKFIELD_TEST_BUILD=0`. Each is in the common block and was broken again today. ~1 h with tests.
3. **The 12-14 proposals:** (1) tools refusing heavy work near a launch: narrow it to a warning from `pushq.py join`
   when a named launch falls inside the joiner's gate (no job ran into a launch today; the queue did); (2) M7 and
   the game lane: folded into 1 above; (3) reuse main's build across worktrees: still the largest cost (11.6-17.0
   min a rebuild in each worktree for each pipeline push, and every worktree stale when the shared cache gains a set).
