---
name: record-decision
description: Append an architectural or scope decision to World-Builder memory so future sessions do not re-decide it. Use whenever a choice is made between real alternatives, or a previous decision is reversed.
---
# Record a decision

IDs are keyed by issue (D108.1): `D<issue>.<n>`. They cannot race between lanes, so take one whenever you write the
entry; never renumber. No issue for it yet? Open one first (`gh issue create`, format in `world-builder/backlog/README.md`).

1. `git fetch -q && python world-builder/decisions.py next <issue>` prints the ID (e.g. `D107.1`).
2. Append to `world-builder/memory/decisions.md` (never edit earlier entries):

```
## D<issue>.<n>: <short title: the rule, not the task>
<YYYY-MM-DD>. #<issue>. <The decision in one or two sentences.>
Why: <the reason, with numbers>.
Rejected: <the alternatives and why each lost>.
Consequences: <what changes, what is UNVERIFIED, when to revisit>. [Supersedes D<n>.]
```

3. If it supersedes an entry, append `Superseded by D<new>.` under the old entry: the only permitted edit.
4. `python world-builder/decisions.py index` (check.py fails if the index is out of step).
5. If the decision came from a mistake, also add the lesson to `world-builder/memory/lessons.md` under your lane's
   heading.
6. Commit with the change it relates to. Cite the ID in code comments freely: it is final when written.
7. Rewriting your own entry before it is pushed (a review changed the rule)? Squash the edits into one commit before
   you rebase: decisions.md merges by union, and a rewritten entry rebased onto another lane's append came out
   twice, old title and new (D32.1, 2026-12-10). Run `python world-builder/decisions.py check` after every rebase.

D1-D93 are the old single sequence; they keep their numbers.
