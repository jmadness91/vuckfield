# Vuckfield

A walkable 3D Uckfield, England, in Unreal Engine 5, built from public data.
Development is run by **World-Builder**, this repo's own agent framework (`world-builder/`, `.claude/`).

## Start of every session
1. Four lanes run in parallel, one session each in its own worktree (D31, D70): `town`, `buildings`, `unreal`,
   `textures`.
   The SessionStart hook prints `world-builder/STATE.md` (shared) and your lane's file
   (`world-builder/lanes/<lane>.md`, from your branch `lane/<lane>`). Together they are the only source of truth
   for "where are we"; do not reconstruct state from git log or memory. Not in a lane? Ask the owner which.
2. Stay in your lane's files where you can; `git fetch && git rebase origin/main` before starting and before
   every push (other lanes push to main all day).
3. If the task touches a decision area, read `world-builder/memory/decisions.md` first.
4. Pick the skill that fits (`.claude/skills/`) rather than improvising a process.

## Layout
| Path | What | Edited by |
|---|---|---|
| `regions/<id>.json` | Region definitions: BNG bbox, origin, landmarks, acceptance criteria | `add-region` skill |
| `pipeline/` | Python: OSM + EA LIDAR -> glb meshes + manifest | pipeline-engineer agent |
| `build/regions/<id>/` | Generated, built locally, never committed (D17): `python -m vuckfield build all` | pipeline only, never by hand |
| `unreal/` | UE5 project; `Content/Python/vuckfield_ue` imports regions | unreal-engineer agent |
| `world-builder/` | Shared state, memory, roadmap, framework checks | every session via `handoff` |
| `world-builder/lanes/` | Each lane's own state file | that lane only, via `handoff` |
| GitHub Issues | The backlog: one issue per open problem or idea, `lane:` label (D32; conventions in `world-builder/backlog/README.md`) | any session, `gh issue` |
| `.claude/agents`, `.claude/skills` | World-Builder agents and skills | framework changes only |

## Rules
- **Commit and push after every step that works** (standing permission from the owner): rebase on `origin/main`,
  tests and check, `git push origin HEAD:main`. Unpushed work is lost work; a stopped run must cost minutes, not
  the session. Never force-push main.
- Claude builds all Unreal-side work itself; the owner judges looks and direction, not editor steps.
- **One Unreal run at a time on this PC**: only the `unreal` lane runs `build_headless.ps1`, on main as rebased;
  it records the verdict in STATE.md's "Unreal check". Other lanes' work is unverified in Unreal until then.
- **Preview a visual change** with `pipeline/tools/render_glb.py` (Blender, headless, about a minute; D71) before
  pushing it; the Unreal check stays the gate.
- **End every session with the `handoff` skill** (updates `STATE.md`, commits, pushes).
- Regions are the unit of work. Grow the world by adding regions, not by enlarging one.
- Generated files (`build/`, `unreal/Content/Vuckfield/`) are never hand-edited; change the pipeline and rebuild.
- Every pipeline change: `cd pipeline && python -m pytest -q` and `python ../world-builder/check.py` must pass.
- Data must be open-licensed and attributed in `world-builder/memory/sources.md`.
- Unreal cannot run in the cloud container. Anything Unreal-side is **unverified** until the user
  confirms it in the editor; say so explicitly and record the result in `STATE.md`.
- Framework growth is earned: add an agent, skill or tool only when a real task needed it twice.
