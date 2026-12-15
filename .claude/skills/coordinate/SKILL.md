---
name: coordinate
description: Run the four Vuckfield lanes as background agents from the main checkout - brief and spawn them, relay between them, schedule the PC's Unreal checks and Blender use, send the owner screenshots, keep a process log, and pause with a retro. Use when the session's task is to coordinate the lanes rather than work in one.
---
# Coordinate the lanes

You are the integrator on `c:\source\vuckfield` (branch main). Lanes are background agents, one per worktree
(`.claude/agents/<lane>-lane.md`: town, buildings, textures, unreal). They cannot message you or each other mid-run:
each stops with a report (`STATUS / PUSHED / NEEDS / SLOWED / LESSONS / NEXT`) and you resume it with SendMessage.

## Start
1. Read CLAUDE.md, STATE.md, `lanes/*.md`, roadmap.md, lessons.md (Promoted, Process) and any decisions the
   session's goals name. Check every worktree is clean and on its lane branch (`git -C <wt> status -sb`), nothing
   running (`tasklist | grep -i -E 'unreal|blender'`), the push queue empty (`pushq.py status`).
2. Start the process log in the scratchpad (`process-log.md`): sections Framework / Lanes / Unreal runs (tier, sha,
   start-end, minutes by phase) / Reviews (lane, issue, round, verdict, cause) / Context-outs / Owner questions
   (asked, answered, turnaround) / Relays by hand (count repeats). One line per event, with times.
3. Do integrator work (framework changes on main) before spawning lanes that read the files you change.

## Brief template (spawn with `run_in_background: true`; subagent_type `<lane>-lane`, or `general-purpose` with
the agent file's text pasted when the type is not loaded)
```
You are the Vuckfield <lane> lane, worktree c:\source\vuckfield-<lane> (branch lane/<lane>). Session <n>.
Goals, in order: <issue numbers with one line each: the done-when, the camera file to commit>.
Known from other lanes since your last session: <relayed facts, pushes that move your base, answers from the owner>.
Issues to watch: <#n: the shared issue where another lane asks or answers; read new comments before each step>.
Unreal: main verified up to <sha>; the next check is <tier>, launching at <time>: from then start nothing heavy that
would still run (no Blender, no full pytest, builds at --jobs 1).
Rules you must keep (also in your agent file): never git stash (WIP on pushed wip/<lane>-* branches); scripts via
the Write tool and python -I with the lane's venv; tests with VUCKFIELD_BLENDER=C:\nonexistent\blender.exe;
docs-only pushes: check.py + the two quick test files (D108.10); decisions D<issue>.<n> (decisions.py next), append-only; a
pipeline-changing push through pushq.py; the reviewer agent before every visual or pipeline push; the camera file in
the same commit; tools your lane file names on a pushed wip/<lane>-s<n>-scripts branch; handoff at the end, past
~250k tokens of context, or after a pushed item past 2-3 h.
Capture lessons as they happen; your final report and handoff include "what slowed me / what I'd change", with
numbers.
Stop and report (STATUS / PUSHED / NEEDS / SLOWED / LESSONS / NEXT) when you push a visual change, when you need an
Unreal check, an owner answer or another lane, and when you hand off.
```

## Relay
- SendMessage reaches a lane that is still running at its next tool call ("queued for delivery"): send a relay as
  soon as you have it, not when the lane next stops. A stopped lane is resumed by the same call.
- On each report: log it; act on NEEDS; resume the lane with what it needs or its next goal. Relay facts that move
  another lane's base (a pipeline push it will rebase onto, a shared surface changed, a review it must give) to that
  lane when you next resume it, in the brief's "Known from other lanes" form.
- A cross-lane review (the change touches what another lane owns): ask the author to run the reviewer "as the <other>
  lane"; for anything large, resume the other lane with the diff range to review it itself.
- Lane-to-lane questions go on the shared issue, not through you: name it under "Issues to watch" in both briefs
  (D108.10). Relay by hand only what has no issue, or an answer a lane has not picked up by its next report.
  The issue route misses across a handoff (2026-12-13: textures missed unreal's #156 answer; textures' ack waited a
  whole town session): a fresh lane's brief names, under "Known from other lanes", every ack or review it owes on an
  issue, first in its goals.
- A lane's reviewer reports to you once its lane has stopped (three times on 2026-12-13): save the verdict to the
  lane's scratch folder and relay it at once, with its path. While the lane still runs ("waiting on its own background
  work"), the harness only notifies you: the lane has the verdict (both times on 2026-12-14), so send nothing.
- The third time you relay the same kind of message by hand, write the lesson and propose a mechanism.
- Check a relayed claim against its file when one exists (`captions.txt`, a log, the issue): on 2026-12-15 I relayed
  a camera "MOVED" that captions.txt did not say.

## Schedule the PC
- **Unreal (one run at a time, the unreal lane only).** `-Quick` per batch: once one or more visual pushes with
  camera files have landed since the last check and no lane expects to push another within ~20 min (or a lane waits
  on it). `-Full` when due (24 h after the last full: STATE.md says when), and after any change to `unreal/`: **call
  it at a pause, or first thing before the lanes start building** (D108.10: a mid-day full cost the lanes ~100 min on
  2026-12-10; at 00:24 and at the pause on 2026-12-11 it cost them nothing); a full falling due mid-session waits for
  the next pause unless an `unreal/` change needs checking before more pushes build on it. Resume
  the unreal lane with the tier and the shas it covers; it waits for running Blender renders to end, then runs.
  Before calling one, look at the push queue: a lane holding the turn cannot finish its gate while the editor runs
  (no full pytest), so call the check after that push lands, and let it carry it (2026-12-10: one -Quick carried
  town's join and textures' #127 instead of two).
- **Warn lanes before a check** (it holds the PC 15-60 min), not before a short experiment: their own rule follows
  the editor (`tasklist`), not your messages. **Name the launch time** ("from 01:50 start nothing heavy that would
  still run then"), not "until the editor exits": a build or pytest started minutes before the editor runs through
  its pipeline step (seven times, 2026-12-10/11/13/14: the 01:50 quick's pipeline took 11.2 min against 7.7), and ask
  each lane to confirm nothing heavy will run past it (2026-12-13 20:05: the one overlap was smaller). Warn 15 min
  ahead, not 10: on 2026-12-14 a lane's reviewer, started before the warning reached the lane, ran a full pytest into
  the launch, and a lane spawned with the warning started two builds at 06:17-06:18 anyway. Fold a short
  experiment into the check's slot (2026-12-11: #128's and #136's ran straight after quicks, 5 and 3.5 min).
- **A queue turn taken just before a -Full is held for its length** (town, 2026-12-11: 60 min, build at --jobs 1 29.5
  min, pytest waiting for the editor): let a lane join after the full, or hold the full until the push lands. Since
  D108.12 the holder builds before the launch and runs its pytest in the check's Unreal step (three gates did so on
  2026-12-15), so a turn near a launch no longer needs the check moved: re-time only when the check must carry that
  push, and name the time once (the 12-15 -Quick moved twice, 14:45 -> 15:05 -> 15:35; unreal idled ~60 min).
  With every other lane paused, no named time is needed: the unreal lane launches when its own push lands.
- **Blender:** free whenever no Unreal run is on; render_glb refuses during one. Two lanes rendering at once is fine.
- **CPU:** during a check's pipeline step (~14 min for 11 regions) lanes keep to light work; in its Unreal step the
  push turn's holder may build at --jobs 2 and run the full pytest, the others --jobs 1 (D108.12, `pushq.py status`
  says which step: build_headless.ps1 records it; two lanes at --jobs 2 held the CPU at 100 % on 2026-12-14). Kept
  (D108.14): the 12-15 -Full's Unreal step took 42.8 min with town's whole gate inside it, against 39.4 and 39.7
  clean; the load cost only the levels phase (+2.9 min). Under that load `tasklist` itself took over 2 min (30
  Python jobs): read `pushq.py status` instead. A -Full costs the lanes most:
  on 2026-12-10 buildings lost ~75 min and town ~25 to gate builds held at --jobs 1. Call fulls when lanes are
  between items, or at a pause.
- **Push queue:** `python world-builder/pushq.py status` shows who holds the turn; a turn not renewed (`pushq.py turn`) for 45 min is
  dropped; if a lane stalls holding it, resume it or `done` it yourself. A turn under load takes 25-40 min (rebuild
  ~14, full pytest ~14): when two lanes queue, tell the second to prepare (review, preview), not to pre-build.
- **Your own pushes** gate as a lane's do. A background gate's exit code is its last command's (`; echo exit=$?`
  exits 0): read its summary line in a step of its own before the push (2026-12-14: 95f1df1 went out in the command
  that printed 4 failures). New framework logic gets its tests in the same push (pushq.py's check line needed two
  review rounds from another lane's reviewer before it had any).
- **Lane agent files** (`world-builder/lane_agents.py` writes them): change them at a pause. Rewritten while lanes
  ran, the four types vanished from this session's spawnable list (2026-12-10); spawn `general-purpose` with
  "read .claude/agents/<lane>-lane.md as your instructions" when that happens.
- **Scratchpad:** one per coordinator session, shared by every agent; give each brief its folder (`<lane>-s<n>\`)
  and keep your own in `coordinator\`.

## The owner
- Send before/after screenshots as each check's pairs land (standing request): per camera file the 2-4 shots that
  show the change, as full paths, each with one line on what to look at. Artifacts/pages only if asked.
- Questions go to `owner-ask` issues (the lane opens them); relay the owner's answers to the lane and log the
  turnaround. Every lane posts under the owner's GitHub account, so a comment's author says nothing: read the text.

## Pause (owner's word, or the end of the session)
1. Resume every lane with "finish or park your current item (WIP on its wip/ branch), hand off, report". Wait for all.
2. The last check: `-Quick` if anything visual landed since the last one; `-Full` if due before the next session.
3. Retro, from the process log, appended to `world-builder/memory/retros.md`: what went well; what slowed us, with
   numbers (check minutes by phase, rebuild cycles, review rounds and causes, context-outs, queue waits, owner
   turnaround); lessons that repeated. Promote any lesson seen twice (CLAUDE.md, a skill, an agent, a check in
   check.py), prune the superseded ones, record a decision when the process changes. Framework growth is earned.
4. Send the owner: the best screenshots, the retro, the framework-change proposals as concrete file edits (made
   already where standing permission covers them), and a kickoff prompt for the next session (goals by lane, open
   owner asks, when the next full is due).
5. Push everything; check every worktree is clean and the push queue empty.
