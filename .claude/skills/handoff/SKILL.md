---
name: handoff
description: End-of-session (or pre-risk) checkpoint - update your lane's state file, run checks, commit, rebase on main and push so the next session can resume with zero loss. Use at the end of every session, when the context grows long, after a pushed item once a session has run 2-3 hours, and before any long or risky operation.
---
# Handoff

You work in one lane (D31): your branch is `lane/<lane>` and your state is `world-builder/lanes/<lane>.md`. Other
lanes push to main at the same time, so touch only your own lane file.

1. **What slowed me / what I'd change.** Before writing state, list with numbers: minutes lost and to what (a rebuild
   after a rebase, a review FAIL and its cause, a failed check, waiting on the push queue or a GPU slot, context
   spent re-reading). Each that could recur and is not yet in `world-builder/memory/lessons.md` -> a lesson under
   your lane's section now; one that needs work -> an issue. Put the list in your final report too.
2. Rewrite `world-builder/lanes/<lane>.md` (keep its headings; under 80 lines, check.py enforces it):
   - **Now**: what this lane is on, one or two lines.
   - **Done this session**: concrete, verifiable items (commits, counts, issue numbers). For each visual change: its
     camera file (`world-builder/cameras/<issue>-<slug>.json`, committed with it) and how far it is verified:
     **UNVERIFIED** (no Unreal check since), **QUICK-VERIFIED on <sha>** (a `-Quick` run: world level only, no
     walks), or **PASS on <sha>** (a `-Full`); how it LOOKS stays the owner's until an `owner-ask` is answered.
     Read STATE.md's "Unreal check" for what main is verified up to.
   - **Next**: the 1-3 next actions, as issue numbers, specific enough to start without asking.
   - **Blocked / waiting on user**: the `owner-ask` issue numbers (open one for any new question: the question,
     where to look, what each answer does; labels `owner-ask` and your lane). No owner questions in STATE.md.
   - Update `Last updated`.
   In STATE.md change only the milestone line (when a milestone moves) and, for the unreal lane, the **Unreal
   check** section (the last run and what main is verified up to), with the run's full entry, phases in minutes, in
   `world-builder/memory/unreal-checks.md`.
3. New decisions -> `record-decision` (IDs `D<issue>.<n>`; never renumber). Tick roadmap boxes only for passed exit
   tests. Problems found and not fixed -> GitHub issues with your lane label (`world-builder/backlog/README.md`);
   issues fixed -> write the comment ("Fixed in <sha>", how verified) to a file, `gh issue comment <n> --body-file
   <file>`, then `gh issue close <n>` (backticks inside `--comment "..."` run as shell commands).
4. Checks, each gated on its own exit code (never piped), `python world-builder/check.py` from the root first:
   docs-only handoff (every changed file a `.md`) -> `VUCKFIELD_TEST_BUILD=0 python -m pytest -q
   tests/test_pipeline.py tests/test_inputs.py --deselect tests/test_pipeline.py::test_textures_tile_seamlessly` in
   `pipeline/` (~25 s; CI runs the full suite, D108.10, D108.12); with code
   changes -> the full pytest, after `python -m vuckfield build changed` when the pipeline's inputs changed.
5. Commit (`git add` your files, `git commit -F <file>`), then `git fetch origin && git rebase origin/main`.
   decisions.md, decisions-index.md and lessons.md merge by union (`.gitattributes`): no conflict, but run
   `python world-builder/decisions.py index` if check.py says the index is out of step. If the rebase brought other
   lanes' pipeline commits, run step 4 again (pipeline changes of your own: through `pushq.py`). Then
   `git push origin HEAD:main`; if rejected, fetch, rebase and push again (with pipeline changes of your own: back
   to `build changed` and the tests first, holding your `pushq.py turn`). Confirm the push; an unpushed handoff did
   not happen. Delete your merged `wip/` branches, or say in the lane file why one stays.
