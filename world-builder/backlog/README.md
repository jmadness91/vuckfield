# Backlog

Everything we know needs doing that is not being done right now. One file per item, shaped like a
GitHub issue so the whole backlog can move to GitHub Issues later without rewriting anything (D14).

`STATE.md` says what is happening now and lists the next 1-3 item ids; this folder holds the rest.
`world-builder/check.py` validates every file, so the format cannot drift.

## An item
File: `NNNN-short-slug.md` (4-digit id, never reused). Front matter, then the issue body:

```markdown
---
id: 12
title: One line, says what is wrong or wanted (becomes the issue title)
state: open                 # open | closed
labels: [type:bug, area:pipeline, priority:p1]
milestone: M1               # a roadmap.md milestone (M0..M4), or empty
created: 2026-12-06
closed:                     # date, when state is closed
github:                     # issue number, once ported
---
## Problem
What is wrong or missing, in a few lines.

## Evidence
Numbers, files, screenshots, commits: how we know.

## Done when
A check someone can run: a test, a criterion, a screenshot that shows it.
```

Open items must have `## Done when`. Close an item by setting `state: closed`, `closed:` and adding a
`## Resolution` line with the commit. Don't delete closed items: they become closed issues.

## Labels
Exactly one `type:`, at least one `area:`, exactly one `priority:` on every item. check.py reads this table.

| Label | Meaning |
|---|---|
| `type:bug` | Something built is wrong |
| `type:feature` | Something not built yet |
| `type:chore` | Upkeep: repo, tooling, docs |
| `type:decision` | A choice to make (record it with `record-decision` when made) |
| `type:learning` | A hands-on Unreal learning step for the owner |
| `area:pipeline` | Python pipeline and generated outputs |
| `area:unreal` | The UE5 project and importer |
| `area:data` | Source data (OSM, LIDAR), including fixing OSM itself |
| `area:framework` | World-Builder: agents, skills, checks, this backlog |
| `priority:p1` | Next up |
| `priority:p2` | Soon |
| `priority:p3` | Later |
| `needs:owner` | Waiting on the owner (Jack); Claude cannot do it alone |

## Porting to GitHub (when we do it)
1. `gh label create <label>` for each row above; `gh api` or the web UI to create milestones named as the
   `## M<n>: ...` headings in `roadmap.md`.
2. For each file in id order: `gh issue create --title <title> --body <body> --label <labels joined by ,>
   --milestone "<roadmap heading for milestone>"`; then `gh issue close <n>` if `state: closed`.
3. Write the issue number into `github:` and commit, so nothing is ported twice.
Write the script for this when we port (it is ~30 lines); until then the format is the contract.
