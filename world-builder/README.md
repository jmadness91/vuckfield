# World-Builder

An agent framework for building virtual worlds, starting with Vuckfield. It exists to do one thing:
let a sequence of Claude sessions (and you) keep building the same world without losing context,
repeating mistakes, or re-deciding settled questions.

It currently lives inside this repo. It becomes a standalone framework when a second world gives
evidence of what is generic (decision D8).

## Design principle
World-Builder is built **on** Claude Code's native primitives, not beside them. There is no custom
orchestrator, queue or runtime. That is deliberate: a bespoke agent runtime is a second
product to maintain, and the world is the product.

| Capability | Mechanism | Where |
|---|---|---|
| Agents | Claude Code subagents with narrow roles and tool sets | `.claude/agents/*.md` |
| Skills | Repeatable procedures, invoked by name | `.claude/skills/*/SKILL.md` |
| Context management | A shared state index plus one state file per lane, injected at session start by a hook | `world-builder/STATE.md`, `world-builder/lanes/`, `.claude/settings.json` |
| Long-term memory | Append-only decision log, lessons, data-source register | `world-builder/memory/` |
| Plan | Milestones with exit criteria | `world-builder/roadmap.md` |
| Backlog | GitHub Issues, a `lane:` label each (D32) | `world-builder/backlog/README.md` |
| Parallel work | Three lanes, each a Claude Code session in its own git worktree (D31) | `world-builder/new_lane.ps1` |
| Guardrails | Framework integrity check + pipeline tests, run in CI | `world-builder/check.py`, `.github/workflows/ci.yml` |

## Agents
| Agent | Owns | Does not touch |
|---|---|---|
| `cartographer` | Region definitions, data sources, data QA | Unreal, mesh code |
| `pipeline-engineer` | `pipeline/` code and `build/` outputs | Region scope decisions, Unreal |
| `unreal-engineer` | `unreal/` project, config, import scripts | Pipeline geometry |
| `reviewer` | Read-only verification against acceptance criteria | Anything (reports only) |

Each lane's main session is the orchestrator for its lane: it reads STATE and its lane file, chooses a skill,
delegates to agents, and hands off. Agents never update state files; only the lane's session does, via `handoff`.

## Lanes (D31)
Three Claude Code sessions build in parallel, each in its own working copy so they never share uncommitted files,
`build/` outputs or git's index:

| Lane | Owns | Agents it leans on |
|---|---|---|
| `town` | Regions, terrain, roads and streets, water, bridges, seams, the world join (M5) | `cartographer`, `pipeline-engineer` |
| `buildings` | Building geometry: roofs, facades, doors | `pipeline-engineer` |
| `unreal` | `unreal/`: importer, materials, lighting, player; runs the Unreal check for every lane | `unreal-engineer` |

- Set up a lane: `world-builder\new_lane.ps1 <lane>` makes `c:\source\vuckfield-<lane>` (branch `lane/<lane>`,
  own venv and `build/`, shared `data/cache`). Open that folder in VS Code, or run `claude` in it.
- Every lane pushes straight to main after rebasing (`git push origin HEAD:main`); lane branches are local.
- Shared files (`pipeline/vuckfield/build.py`, `meshes.py`, the manifest format, `decisions.md`, `lessons.md`):
  small commits, rebase first; on a numbering clash in decisions or lessons, the later one renumbers.
- Unreal runs one at a time on the owner's PC, so only the `unreal` lane runs `build_headless.ps1`.
- A fourth lane is a row in STATE.md's Lanes table, a `lanes/<lane>.md`, a `lane:` label, then `new_lane.ps1`.

## Skills
| Skill | When |
|---|---|
| `add-region` | Extending the world to a new street/area |
| `build-region` | Regenerating a region's assets after pipeline or data changes |
| `record-decision` | Any choice a future session might otherwise re-litigate |
| `handoff` | End of every session, or before any risky operation |

## Context budget rules
- `STATE.md` and each lane file stay under ~80 lines. Detail goes to memory files; they link to them.
- `decisions.md` and `lessons.md` are append-only; supersede entries rather than editing them.
- Agents receive a self-contained brief (goal, files, acceptance), never "see above".
