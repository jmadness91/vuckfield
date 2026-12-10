# Backlog: GitHub Issues

Everything we know needs doing that is not being done right now is a GitHub issue on this repo (D32). Until
2026-12-07 it was one file per item in this folder; those were ported 1:1 (issue #N is old backlog item N, so
`#0008` in older notes is issue #8) and the files removed. `world-builder/check.py` fails if item files come back.

Why GitHub: three lanes work in parallel (D31). Issues number themselves (two lanes can't both make #32), a
`lane:` label says who is on it, and the owner can read and comment from anywhere.

## An issue
Title: one line, says what is wrong or wanted. Body:

```markdown
## Problem
What is wrong or missing, in a few lines.

## Evidence
Numbers, files, screenshots, commits: how we know.

## Done when
A check someone can run: a test, a criterion, a screenshot that shows it.
```

```
gh issue create --title "..." --body-file body.md --label "type:bug,area:pipeline,priority:p3,lane:buildings" --milestone "M1: Looks like Ridgewood, not a diagram"
gh issue list --label lane:buildings              # a lane's queue
gh issue close 8 --comment "Fixed in <sha>"       # with the commit that fixed it
```

Refer to issues as `#8` in commits, STATE and lane files, decisions and lessons.

## Labels
Exactly one `type:`, at least one `area:`, exactly one `priority:`; open issues being worked on carry their lane.

| Label | Meaning |
|---|---|
| `type:bug` | Something built is wrong |
| `type:feature` | Something not built yet |
| `type:chore` | Upkeep: repo, tooling, docs |
| `type:decision` | A choice to make (record it with `record-decision` when made) |
| `type:learning` | A hands-on Unreal learning step for the owner (descoped 2026-12-06) |
| `area:pipeline` | Python pipeline and generated outputs |
| `area:unreal` | The UE5 project and importer |
| `area:data` | Source data (OSM, LIDAR), including fixing OSM itself |
| `area:framework` | World-Builder: agents, skills, checks, this backlog |
| `priority:p1` | Next up |
| `priority:p2` | Soon |
| `priority:p3` | Later |
| `needs:owner` | Waiting on the owner (Jack); Claude cannot do it alone |
| `lane:town` | The town lane: regions, terrain, roads, streets, water, bridges, seams |
| `lane:buildings` | The buildings lane: building geometry, roofs, facades, doors |
| `lane:unreal` | The Unreal lane: importer, materials, lighting, player; runs the Unreal check |
| `lane:textures` | The textures lane: surface textures, which surface gets which, PBR maps, UVs |
| `owner-ask` | A question for the owner (D108.3): the question, where to look, what each answer does; with its lane's label |

Milestones are the roadmap's (`M1: Looks like Ridgewood, not a diagram`, ...).
