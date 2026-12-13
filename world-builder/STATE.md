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
  Next region: to choose (#32). Direction (D15):
  realistic town first; people deferred (#22). Claude builds all Unreal-side work.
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
- Last run: 2026-12-11 06:21-07:17, **-Full on 18ef948** (textures' #127 step 2 dffcd9a D127.3, town's #142 aab1252
  D142.1, buildings' D59.2 2eb6607..e4192e0; the unreal lane's #139, #138 and the s17 batch 48b4f57 with D136.1):
  **AUTOMATION PASS, VERIFIED**, 55.8 min: pipeline 10.7 (all 11 rebuilt), levels + world 17.8, shots 4.0 (12.6 on
  8c759dc: D136.1's region shots 3.0 for 102), walks 21.9 (58, none retried). New bytes: every roads.glb and
  buildings.glb, 9 street landmarks, town-centre's rail.glb. Pairs as meant: `127-paving` (asphalt footways, 450 mm
  flags, gravel paths; the kerb's top edge clean at full size), `142-strips` (mixed with #127's materials),
  `59-sawmill-close` (both houses two storeys under gables). D136.1 holds: each region view changed no more than its
  world twin. #138: 0 meshes lost colour in 72 files. #128: a sparse session; forcing the textures loaded 833 MB and
  changed the view 0.00 %.
- Before it: 2026-12-11 03:33-03:52, **-Quick on 73a3168** (#59 D59.1, #106, #127 step 2 D127.2): **PASS,
  QUICK-VERIFIED**, 18.6 min.
- **Main is verified up to 18ef948** (full). Next full due by 06:21 on 2026-12-12, or sooner if `unreal/` changes.

## Owner asks
Each is an issue labelled `owner-ask`, with where to look and what each answer does: `gh issue list --label
owner-ask`. Answer in a comment there, or tell the coordinator. Open on 2026-12-11 (none answered since 12-10):
- The town: #109 walk it; #119 the buildings pairs; #120 the town pairs; #13 Street View (M1's exit test).
- Buildings: #141 two blocks of flats' height; #110 capped flights; #111 doors facing gardens; #131; #99 outbuildings.
- Textures: #114 the woods' floor (sunlit litter reads orange: three options); #112 slate ridges; #113 tile-hanging.
- Town: #132 Budletts (A272 shelf, sawmill door, its bbox); #115 Eastbourne Road S; #42 bridge pavements; #116;
  #117 conifers.
- Unreal and other: #54 the land past the edge; #62 the black past region levels; #118 old wip branches; #22 what Vuckfield becomes.

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
