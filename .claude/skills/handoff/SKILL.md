---
name: handoff
description: End-of-session (or pre-risk) checkpoint - update your lane's state file, run checks, commit, rebase on main and push so the next session can resume with zero loss. Use at the end of every session and before any long or risky operation.
---
# Handoff

You work in one lane (D31): your branch is `lane/<lane>` and your state is `world-builder/lanes/<lane>.md`. Other
lanes push to main at the same time, so touch only your own lane file.

1. Rewrite `world-builder/lanes/<lane>.md` (keep its headings; stay under ~80 lines):
   - **Now**: what this lane is on, one or two lines.
   - **Done this session**: concrete, verifiable items (file paths, counts, commits). Unreal-side effects are
     UNVERIFIED until an Unreal check (STATE.md, "Unreal check") ran on a commit that includes them, and how it
     LOOKS until the owner has seen it.
   - **Next**: the 1-3 next actions, as issue numbers (`#31`), specific enough to start without asking.
   - **Blocked / waiting on user**: exact asks.
   - Update `Last updated`.
   In `STATE.md` change only: the milestone line (any lane, when a milestone moves), the **Unreal check** section
   (the unreal lane, after each run), and your own lines under **Owner asks**.
2. New decisions -> `record-decision`. New lessons -> `world-builder/memory/lessons.md`. Tick roadmap boxes only
   for passed exit tests. Every problem found and not fixed -> a GitHub issue with your lane label (format:
   `world-builder/backlog/README.md`); issues fixed this session -> `gh issue close <n> --comment "Fixed in <sha>"`.
3. `cd pipeline && python -m pytest -q` and `python world-builder/check.py` from the root.
4. Commit (`git add -A && git commit`), then `git fetch origin && git rebase origin/main`. If the rebase brought
   other lanes' commits in, run step 3 again. A conflict in `decisions.md` or `lessons.md`: keep both entries and
   renumber yours to the next free number. Then `git push origin HEAD:main`; if it is rejected (another lane pushed
   first), fetch, rebase and push again. Confirm the push succeeded; an unpushed handoff did not happen.
