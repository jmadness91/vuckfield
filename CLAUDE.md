# Vuckfield

A walkable 3D Uckfield, England, in Unreal Engine 5, built from public data.
Development is run by **World-Builder**, this repo's own agent framework (`world-builder/`, `.claude/`).

## Start of every session
1. Four lanes run in parallel, one session each in its own worktree (D31, D70): `town`, `buildings`, `unreal`,
   `textures`; a coordinator session on `c:\source\vuckfield` (main) briefs them, relays between them and schedules
   the PC's Unreal runs and Blender slots (skill `coordinate`; lane agents `.claude/agents/<lane>-lane.md`).
   The SessionStart hook prints `world-builder/STATE.md` (shared) and your lane's file
   (`world-builder/lanes/<lane>.md`, from your branch `lane/<lane>`). Together they are the only source of truth
   for "where are we"; do not reconstruct state from git log or memory. Not in a lane? Ask the owner which.
2. Stay in your lane's files where you can; `git fetch && git rebase origin/main` before starting and before
   every push (other lanes push to main all day).
3. If the task touches a decision area, read `world-builder/memory/decisions-index.md` (one line each), then the
   entries in `decisions.md`; and your lane's section of `world-builder/memory/lessons.md`.
4. Pick the skill that fits (`.claude/skills/`) rather than improvising a process.

## Layout
| Path | What | Edited by |
|---|---|---|
| `regions/<id>.json` | Region definitions: BNG bbox, origin, landmarks, acceptance criteria | `add-region` skill |
| `pipeline/` | Python: OSM + EA LIDAR -> glb meshes + manifest | pipeline-engineer agent |
| `build/regions/<id>/` | Generated, built locally, never committed (D17): `python -m vuckfield build changed` | pipeline only, never by hand |
| `unreal/` | UE5 project; `Content/Python/vuckfield_ue` imports regions | unreal-engineer agent |
| `world-builder/` | Shared state, memory, roadmap, framework checks, `pushq.py`, `decisions.py`, `cameras/` | every session via `handoff` |
| `world-builder/lanes/` | Each lane's own state file | that lane only, via `handoff` |
| GitHub Issues | The backlog: one issue per open problem or idea, `lane:` label (D32; `world-builder/backlog/README.md`); questions for the owner labelled `owner-ask` (D108.3) | any session, `gh issue` |
| `.claude/agents`, `.claude/skills` | World-Builder agents and skills | framework changes only |

## Checks, in three tiers (D89)
1. **Every push:** `cd pipeline && python -m pytest -q` (includes `test_unreal_contract.py`, ~7 s, and
   `test_ue_cameras.py`) and `python world-builder/check.py`. A pipeline change first rebuilds what it touched:
   `python -m vuckfield build changed` (D108.2). A **docs-only push** (every changed file a `.md`) runs check.py,
   then `VUCKFIELD_TEST_BUILD=0 python -m pytest -q tests/test_pipeline.py tests/test_inputs.py --deselect
   tests/test_pipeline.py::test_textures_tile_seamlessly` (~25 s), and never rebuilds; CI runs the full suite on every
   push (D108.10, D108.12).
2. **Per batch:** `unreal\Scripts\build_headless.ps1 -Quick` (~17 min), run by the unreal lane at the coordinator's
   call: QUICK-VERIFIED.
3. **Daily, and whenever `unreal/` changes:** `-Full` (~60 min).
- **Every visual change commits its cameras in the same commit:** `world-builder/cameras/<issue>-<slug>.json`
  (format in `unreal/Scripts/cameras.py`; check it with `python -I unreal\Scripts\cameras.py check <file>`). The next
  check shoots befores and afters in one run: `unreal\Saved\Vuckfield\pairs\<stem>-<sha>\`.
- **Preview a visual change** with `pipeline/tools/render_glb.py` (Blender, about a minute; D71) before pushing it,
  only in a GPU slot the coordinator gave; the Unreal check stays the gate.
- **The reviewer agent before every visual or pipeline push**, from another lane's point of view where the change
  touches what another lane owns (shared files, surfaces another lane draws on).

## Rules
- **Commit and push after every step that works** (standing permission from the owner): rebase on `origin/main`,
  tests and check, `git push origin HEAD:main`. Unpushed work is lost work. Never force-push main.
- **A push that changes the pipeline's inputs** (`pipeline/vuckfield/`, `pyproject.toml`, `regions/`, `world.json`)
  **takes its turn:** `python world-builder/pushq.py join <lane> "<what>"`, `wait <lane>`, then rebase, `build
  changed`, test, `turn <lane>` (renews it; exit 4: you lost it, do not push), push, `done <lane>` (D108.2). `pushq.py needs` tells you whether yours does.
- **Never `git stash`** (one stash for every worktree). Keep WIP as commits on a pushed `wip/<lane>-<topic>` branch.
- **Scripts through the Write tool, run with `python -I`** (the lane's own `pipeline\.venv\Scripts\python`): heredocs
  turn backslashes into control characters. Issue and commit text with backticks via `--body-file` / `-F`.
- **Gate each step on its own exit code;** never pipe a test or check into `tail` before `&&`.
- **Decisions** are append-only, IDs keyed by issue: `python world-builder/decisions.py next <issue>` (D108.1);
  skill `record-decision`.
- **Measure what is drawn** (the built glbs), over everything that could have the defect, against main's build;
  grep every reader before changing a shared value (lessons, Promoted).
- Claude builds all Unreal-side work itself; the owner judges looks and direction, not editor steps.
- **One Unreal run at a time on this PC**: only the `unreal` lane runs `build_headless.ps1`, on main as rebased;
  it records the verdict in STATE.md and `world-builder/memory/unreal-checks.md`. Blender refuses while Unreal runs;
  while the GPU is promised, run tests with `VUCKFIELD_BLENDER=C:\nonexistent\blender.exe`. Never rebuild `build/`
  under a running check.
- Regions are the unit of work. Grow the world by adding regions, not by enlarging one.
- Generated files (`build/`, `unreal/Content/Vuckfield/`) are never hand-edited; change the pipeline and rebuild.
- Data must be open-licensed and attributed in `world-builder/memory/sources.md`. Art assets may also be free
  UE-only ones (Fab Standard; D155.1): never committed or seeded, git-ignored, each with an open fallback.
- Anything Unreal-side is **unverified** until an Unreal check ran on it, and how it looks until the owner saw it.
- **Hand off** (skill `handoff`) at the end of every session, when the context grows long, and after a pushed item
  once a session has run 2-3 hours: a fresh session costs minutes, a lost one costs hours.
- Framework growth is earned: add an agent, skill or tool only when a real task needed it twice.

## Continuous refinement
Improve the process as well as the product. When something costs time or breaks (a failed check, a review FAIL, a
rebuild after a rebase, a session out of context, a message relayed by hand for the third time), write the lesson
then: `world-builder/memory/lessons.md` under your lane, or an issue if it needs work. Every final report and handoff
says "what slowed me / what I'd change", with numbers. At each pause the coordinator runs a retro and promotes any
lesson seen twice into this file, a skill or an agent (D108.4).
