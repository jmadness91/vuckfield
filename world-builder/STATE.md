# Vuckfield state

Last updated: 2026-12-11

Shared index (D31). Four lanes (D70) build in parallel, one Claude Code session each in its own worktree, run by a
coordinator session on `c:\source\vuckfield` (main; skill `coordinate`). Each lane's own state (Now / Done / Next /
Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this file. Backlog: GitHub Issues
(D32), `gh issue list --label lane:<lane>`; questions for the owner: `gh issue list --label owner-ask` (D108.3).

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  11 regions, the rest in the order D33 sets, edges on the surround's 25 m grid and off buildings, D32.2 and D40;
  a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre), `hempstead` (east of the centre), `ridgewood` (south of N 119500),
  `new-barn-lane` (west of Lewes Road), `forge-rise` (the interior hole), joined in `L_uckfield` (D20); all Unreal
  PASS; and `budletts` (north of ringles-cross, joined in f35d3fc, full PASS on 8c759dc). Play starts on Nursery Lane.
  Next region: to choose (#32). Direction (D22.1):
  a zombie survival game in the real Uckfield; the realistic town first, M6 the lived-in look (#156-#159),
  M7 drive (#160), the game designed with the owner (#162). Claude builds all Unreal-side work.
- Framework (#108, D108.1-D108.10, 2026-12-10/13): decision IDs `D<issue>.<n>`; pipeline-changing pushes take turns in
  `world-builder/pushq.py`; `python -m vuckfield build changed` rebuilds only regions whose recorded inputs changed
  (comments and docstrings do not count); `world-builder/mutate.py` for mutation checks; lane agents from
  `world-builder/lane_agents.py`; retros in `world-builder/memory/retros.md`.
- History before the lanes (2026-12-07): git log and decisions D1-D30.

## Lanes
| Lane | Folder (branch) | Owns | State |
|---|---|---|---|
| `town` | `c:\source\vuckfield-town` (`lane/town`) | Regions, terrain, roads, streets, water, bridges, seams, world join | `lanes/town.md` |
| `buildings` | `c:\source\vuckfield-buildings` (`lane/buildings`) | Building geometry: roofs, facades, doors | `lanes/buildings.md` |
| `unreal` | `c:\source\vuckfield-unreal` (`lane/unreal`) | `unreal/`; runs the Unreal check for every lane | `lanes/unreal.md` |
| `textures` | `c:\source\vuckfield-textures` (`lane/textures`) | Surface textures and which surface gets which (D70) | `lanes/textures.md` |

Rules: touch only your lane file (this file: the milestone line; the unreal lane the Unreal check). Rebase on
`origin/main` before every push; push with `git push origin HEAD:main`; a pipeline-changing push queues first
(`pushq.py`). Set up or re-create a lane with `world-builder\new_lane.ps1 <lane>`; keep `c:\source\vuckfield`, it
holds the shared `data/cache`. Lane agents: `.claude/agents/<lane>-lane.md`.

## Unreal check
Run by the unreal lane only, at the coordinator's call, in tiers (D89): 1 the contract test on every push; 2
`-Quick` per batch (world level only; QUICK-VERIFIED); 3 `-Full` daily (and whenever `unreal/` changes). Cameras
for each visual change: `world-builder\cameras\<issue>-<slug>.json`, committed with it; the next check pairs them.
Every run, with phase times and pair folders: `world-builder/memory/unreal-checks.md`.
- Last run: 2026-12-13 20:05-20:23, **-Quick on e29ad25** (town's #143 d7aadbb and #145 9f90dca D145.1, textures'
  #127 step 4 0446547 D127.5, buildings' #148 d48cd65 D148.1): **AUTOMATION PASS, QUICK-VERIFIED**, 17.8 min:
  pipeline 14.2 (all 11 rebuilt; town-centre 815 s), befores 0.65 (25 cameras), world 1.2, shots 1.0, afters 0.6,
  smoke walk 0.2. 1 of 42 world views over 1.0 %: hempstead--aerial 1.23 % (#128's far crowns and a soft session).
  A soft session (#128: 1.55x below 31b95c1's energy), befores and afters alike. Four pairs, as meant (145: no slit
  to see before or after): `unreal\Saved\Vuckfield\pairs\{127-markings,143-road-edge-skirts,145-street-slits,148-trade-shopfronts}-e29ad25\`.
- Before it: 2026-12-13 16:30-16:48, **-Quick on 31b95c1**: **PASS**, 17.6 min. Last full: 13:05-13:43 on
  9223d56, **PASS**, 37.5 min.
- **Main is verified up to 9223d56** (full) and **quick-verified up to e29ad25**. Next full due by 13:05 on
  2026-12-14, called at a pause (D108.10), or sooner if `unreal/` changes.

## Owner asks
Each is an issue labelled `owner-ask`, with where to look and what each answer does: `gh issue list --label
owner-ask`. Answer in a comment there, or tell the coordinator. Open on 2026-12-11 (none answered since 12-10):
- The town: #109 walk it; #119 the buildings pairs; #120 the town pairs; #13 Street View (M1's exit test).
- Buildings: #141 two blocks of flats' height; #110 capped flights; #111 doors facing gardens; #131; #99 outbuildings.
- Textures: #114 the woods' floor (sunlit litter reads orange: three options); #112 slate ridges; #113 tile-hanging.
- Town: #132 Budletts (A272 shelf, sawmill door, its bbox); #115 Eastbourne Road S; #42 bridge pavements; #116;
  #117 conifers.
- Unreal and other: #54 the land past the edge; #62 the black past region levels; #118 old wip branches.

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
