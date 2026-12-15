# Decisions

Append-only. To change a decision, add a new entry that supersedes the old one by number.
Format: `## D<n>: title` / date / decision / why / consequences.

## D1: World-Builder uses Claude Code primitives, no custom runtime
2026-10-11. Agents = `.claude/agents`, skills = `.claude/skills`, context = `STATE.md` + SessionStart hook,
memory = markdown files. Why: a bespoke orchestrator is a second product; the world is the product.
Revisit only if a concrete need cannot be met by subagents/skills/hooks.

## D2: British National Grid (EPSG:27700) is the world coordinate system
2026-10-11. All regions are rectangles in BNG metres. Each region has its own origin for float precision.
Why: UK source data is native BNG, metres are uniform, no projection distortion at town scale.
Consequence: cross-region seams are exact as long as both use BNG; Unreal placement = (origin delta) * 100.

## D3: Terrain from Environment Agency LIDAR DTM 1 m, meshed at 2 m
2026-10-11. Why: open (OGL), 1 m bare-earth, covers Uckfield. 2 m spacing keeps region 1 at 130k triangles.
Terrain ships as a static mesh in M0; Landscape conversion is deferred to M1.

## D4: OSM via the core API `/map` call, not Overpass
2026-10-11. Overpass endpoints were unreachable from the cloud environment; the core API works and is
sufficient for regions under ~4 km^2 (enforced in `Region.validate`). Cached in `data/cache/` (gitignored).

## D5: glTF (.glb) is the pipeline -> Unreal interchange format
2026-10-11. Pure-Python export (trimesh), imported by UE's Interchange. Geometry is converted from
z-up (x east, y north) to glTF y-up with a proper rotation (glTF +z = south) so nothing is mirrored.

## D6: Generated region outputs are committed
2026-10-11. `build/regions/<id>/` (~3 MB per region) is committed so the Unreal side works without a
Python environment. Unreal `.uasset`s generated from it are NOT committed; the import script rebuilds them.
Revisit when the repo exceeds ~200 MB (move to Git LFS or a release artifact).
Superseded by D17.

## D7: Unreal side targets UE 5.4+ with Python editor scripting
2026-10-11. `EngineAssociation` is left blank so the user picks their installed version. Import is an
idempotent Python script exposed as a *Vuckfield* editor menu, not C++. C++ only when Python cannot.

## D8: Framework renamed World-Builder; reuse across worlds is extracted later, not designed now
2026-10-11. The framework is named World-Builder (dir `world-builder/`) because it is intended to build
other worlds later. The pipeline agent formerly named `world-builder` is renamed `pipeline-engineer` to avoid
the clash. Why not split it into a generic package now: with one world there is no evidence of which parts
are generic; guessing produces abstractions that fit nothing. Consequence: when a second world starts,
extract what both actually share (agents, skills, check, state/memory layout) into its own repo, and keep
world-specific content (regions, data sources, Unreal project) here.

## D9: OSM geometry is shifted to match the LIDAR, per region
2026-10-11. Each region build estimates one (dx, dy) that maximises OSM building footprint over raised
LIDAR ground (DSM - DTM) and applies it to all OSM ways. Why: OSM outlines in Ridgewood are offset ~2.4 m
from the EA LIDAR (imagery offset when traced); LIDAR is surveyed to ~0.5 m so it is the reference.
Region 1: shift (-1.86 E, +1.53 N), roof coverage 82% -> 98%. Applied only if coverage rises >= 5 points.
Consequence: adjacent regions may get slightly different shifts; seams must be checked in M3.

## D10: Buildings drive the OSM shift; roads accepted ~1 m off for now; per-building offset only for sampling
2026-10-11. Refines D9. The reviewer measured that roads alone prefer dy 0 to +1 m against the buildings'
+1.53 m (OSM outlines are traced from roofs, which include imagery lean and eaves). One shared shift is kept
because roads drape on the DTM and a 1 m error is not visible at M1 fidelity. Each building's roof is fitted
from LIDAR sampled at a small (<= 1 m, median ~0.35 m) per-building offset, but meshes stay on the shared-shift
OSM footprint so semi-detached pairs do not open gaps. Revisit for kerbs/pavements (M1) or walking (M2).

## D11: Local sessions verify Unreal-side work headlessly; looks still need the user
2026-12-06. On the owner's PC (UE 5.8.4 installed), `unreal/Scripts/build_headless.ps1` runs the same
`build_level` as the editor menu via `UnrealEditor-Cmd -ExecutePythonScript` and prints each region's
PASS/FAIL. A PASS verifies import, placement, scale, orientation and heights; it says nothing about how
textures, roofs or lighting look, which stay UNVERIFIED until the user looks in the editor. Why: before
this, nothing had run in Unreal for two months while the pipeline grew; the first local run took 2 minutes.
Cloud sessions still cannot run Unreal. Refines the CLAUDE.md rule on unverified Unreal work.

## D12: Terrain also ships as a Landscape heightmap, imported by hand for now
2026-12-06. Each build writes `heightmap.png` (16-bit, 1 m, the LIDAR DTM) and a manifest `landscape`
block with the exact import settings; the static terrain mesh stays as the default ground with collision.
Why by hand: UE's Python API has no supported call to create a Landscape from a heightmap (C++ or the
editor UI only), and the import is the owner's planned Landscape learning step. The heightmap refuses to
extend past the downloaded LIDAR (fetched with a 64 m margin) rather than clamping flat. Revisit when
regions move to World Partition: then one landscape spans regions and import should be automated.

## D13: Region meshes import with Nanite off and collide on their real triangles
2026-12-06. After import, `_prepare_mesh` disables Nanite and sets complex-as-simple collision on every
region mesh; the in-editor check requires Unreal's LOD0 triangle count to equal the glb's.
Why: UE 5.8 enables Nanite on import, and this project compiles for SM5, where Nanite meshes draw their
fallback: town-centre's terrain went from 650,000 triangles to 1,046, burying roads and walls, and
collision is cooked from that same LOD0. Default simple collision was also one hull per file (an
invisible lid over all buildings). Rejected for now: SM6 + Nanite with a full-detail fallback - more
moving parts for meshes this small (largest 650k triangles). Revisit for town-wide scale (World
Partition): Nanite or HLODs may then be needed, and the triangle check will say if detail is lost.

## D14: The backlog is local files shaped like GitHub issues
2026-12-06. `world-builder/backlog/NNNN-slug.md`: front matter = issue fields (title, state, labels,
milestone = roadmap M<n>, github number once ported), body = issue text with a required "Done when".
check.py enforces the format and the label set in the backlog README. Why: the owner wants a local backlog
first and GitHub later; one file per item ports 1:1 (`gh issue create` per file) and diffs cleanly, where a
single list file would need parsing and merges badly. STATE.md keeps only the next 1-3 item ids.
Consequence: when porting, write the ~30-line script the README describes and fill in `github:`.

## D15: The realistic town comes first; human life is deferred; the end product is open
2026-12-06. Roadmap keeps M0-M4, adds M5 (whole town on World Partition, the brief's M3) and defers the
brief's M5-M7 (Mass pedestrians, traffic, town routines). The owner is weighing a zombie survival game, so
what fills the town is undecided. Cesium flyover becomes an optional learning step. Why: every candidate
end product needs the same faithful, walkable, colliding Uckfield; building people and traffic now would
be work a survival game might throw away. Revisit when backlog #0022 is decided.

## D16: The player is a Blueprint generated from Python, not C++ or template content
2026-12-06. `vuckfield_ue/player.py` builds the Enhanced Input actions, IMC_Walk, BP_Walker (a Character whose
movement lives in VF_Move/VF_Look/VF_SetSprint, called by the input events) and GM_Vuckfield on every level
build, using UE 5.8's BlueprintGraphEditor Python API. Assets are generated, not committed (like D6).
Why: no C++ toolchain on the PC (Visual Studio is ~20 GB; D7 keeps C++ for when Python cannot); Epic's
first-person template drags in hundreds of MB of shared mannequin/input assets; a hand-built Blueprint cannot
be reviewed or regenerated. Movement in functions lets the automated walk test drive exactly what the keys
drive (Python cannot reach the local player's input subsystem to inject key presses). The owner descoped
their Unreal learning (2026-12-06), so the teaching value of building it by hand no longer applies.
Revisit when gameplay needs C++ (e.g. AI for a survival game, #0022).

## D17: Generated outputs are built locally, never committed
2026-12-06. `build/` is gitignored; every machine runs `python -m vuckfield build all` (README step 2).
Supersedes D6. Why: the repo should hold the recipe (region files + pipeline), not its products; the town
centre alone was 25 MB and every rebuild added ~12 MB of binary history that barely delta-compresses, so a
whole town would bloat the repo. Rejected: Git LFS (GitHub's free tier is 1 GB storage + 1 GB/month
transfer, and still versions every rebuild); committing only a heightmap instead of terrain.glb (halves the
size, keeps the problem). Python is now required to use the project (installed on the owner's PC).
Consequences: tests build any missing region first (`tests/conftest.py`); CI builds both regions and caches
the OSM/LIDAR downloads (`actions/cache` on `data/cache`); `build_headless.ps1` builds missing regions
before Unreal (`-Rebuild` for all); check.py fails if anything under `build/` is tracked. Old outputs
remain in git history (a few MB); purging them would need a history rewrite and force-push, not done.

## D18: CI does not build regions; real-data tests run where the regions are built
2026-12-06. Refines D17's CI consequence. The Environment Agency answers GitHub's runners with HTTP 429 even
after six retries with backoff, so CI runs check.py and the unit tests (manifest-shaped ones on the committed
fixture `tests/fixtures/nursery-lane.manifest.json`) and lists real-data tests as skipped (`-rs`). They run on
the owner's PC and in build_headless.ps1. Rejected: retrying in CI (2.5 min wasted per run, then a false green
via continue-on-error). Revisit with backlog #0025 (seed CI with the source data; needs the owner's OK).
Superseded by D19.

## D19: CI builds every region from a published source-data seed
2026-12-06. Supersedes D18. The owner approved publishing the raw downloads: `pipeline/tools/publish_source_data.py`
packs data/cache (OSM extract + DTM + last- and first-return DSM per region, 14.5 MB, with SHA-256 index and the
ODbL/OGL notice) into the `source-data` GitHub release. CI restores data/cache from actions/cache, else downloads
that asset, builds all regions with VUCKFIELD_OFFLINE=1 (a region missing from the seed fails at once, saying how
to fix it) and runs every test. Why: the EA throttles GitHub's runners, so CI could not otherwise test real data.
Consequence: adding a region or changing a bbox needs a seed refresh (add-region skill step). The same day the git
history was rewritten (git filter-repo) to purge build/ outputs from every commit and both branches force-pushed:
repo 22 MB -> 0.24 MB; old commit hashes changed (backlog #0001's reference was remapped).

## D20: Regions join in one world level placed at BNG offsets; cross-region walks are stitched legs
2026-12-06. `world.json` (repo root) names the world's regions, one world origin (BNG 547400, 120750) and the
start region. `python -m vuckfield world` writes build/world/manifest.json: each region's offset (its origin's
BNG delta from the world origin, cm, north -> -Y), world walks made of per-region walk legs that must meet at
the seam (<= 1 m) and world viewpoints. The importer's `build_world()` places every region's meshes at its
offset in `/Game/Vuckfield/Maps/L_uckfield` (now the editor and game default map) and verifies each region as
it does alone. Region levels stay for single-region work. Why: the M3 exit test is a walk across a seam, which
needs the regions in one level; each region keeps its own origin, road graph and build, so regions stay the unit
of work. Rejected: one enlarged region (breaks "grow by adding regions"); World Partition now (M5 decides that,
with the whole town; three regions are about 60 MB, fine in one level). Consequence: changing the world origin
moves every offset; a new region needs its id in world.json and walk legs that meet its neighbours.

## D21: At a seam a building belongs to the region holding its raw OSM centroid
2026-12-06. Refines D9's consequence. Ownership is decided before the per-region OSM shift, on the raw OSM
centroid with half-open bboxes (min <= c < max), so neighbours agree on every building; the owner then draws it
with its own shift. Each manifest lists `building_ids`; tests/test_world.py fails if a building crossing a seam
is drawn twice or by neither region, or if the terrain steps at a seam. Why: deciding on the shifted centroid
(as before) let two shifts disagree: the first seam check found one building drawn twice (new-town |
town-centre) and one dropped (nursery-lane | new-town). Rejected: one shared shift for the whole world (region
shifts differ by up to 0.5 m for real reasons, D10). Consequence: a building straddling a seam may sit up to
~0.5 m off its neighbour across the seam; nobody will see that at walking scale.

## D22: The OSM shift is one smooth field over the world; each region draws roads exactly up to its edge
2026-12-06. Refines D9 and D21. Each region still estimates its own shift (D9), but OSM geometry is moved by
`align.ShiftField`: a region's own shift from 50 m inside its edge, blending to the mean of the two neighbours'
shifts on a seam (weights clip(0.5 + d / 100 m, 0, 1), d = signed distance to each region's bbox). It depends only
on the regions and their shifts, so neighbours that build independently agree near every seam; road ways are
densified to 10 m first so a seam-crossing segment warps the same in both. Roads are laid 30 m past the edge and
their triangles clipped exactly on the bbox. Why: the reviewer found roads missing at the seams (New Barn Lane,
crossing at 12 deg: 2.0 m of grass), because a per-region constant shift ended each road square through a
different point (gap = shift difference / sin(angle)). Rejected: one shift for the whole world (adding a region
would move every other; imagery offsets can vary across a town); overlapping road ends (z-fights, and still
gaps at shallow angles). Consequence: a region's build reads its world neighbours' source data to estimate their
shifts; a region rebuilt with a new shift makes its neighbours stale, and `world.build` refuses until they are
rebuilt. Tests: roads cover the same stretches of every seam line from both sides at the same height.

## D23: Streets are merged surfaces on the terrain's own triangles, with pavements a kerb higher
2026-12-06. Revisits D10's "revisit for kerbs". Roads are no longer one ribbon per way: `streets.py` unions every
road strip into one carriageway (junction corners rounded to a 4 m kerb radius, near junctions only, so parallel
roads never merge), adds 2 m pavements each side by class (residential to primary; not service, track or the A22
trunk) unless OSM `sidewalk` tags say otherwise or a sidewalk is mapped as its own footway, and puts footways in
the same paved surface. Both surfaces are triangulated inside the terrain mesh's own triangles, so they lie
exactly on the ground: carriageway +3 cm, paved +15 cm, with skirts into the ground that make the 12 cm kerb.
Buildings are cut out of the paved surface; bridge spans are left to their deck ribbons. Why: overlapping ribbons
z-fought at every junction, and a ribbon spanning many terrain cells needed a 15 cm lift (a visible step at its
edge) to stay above the ground. Rejected: ribbons with kerb strips (overlaps remain at junctions); a coarser
triangulation (surfaces would cut into or float off the terrain). Consequence: roads.glb is about a third of
the terrain's triangle count (town-centre 22 MB); roads stay ~1 m north of the LIDAR (D10, #0019), so a pavement
may run up to 1 m off its true line; pavements are not drawn on bridges.

## D24: Front doors face the road; storeys count from the street; pavements run up to frontages
2026-12-06. A house's front wall is the one with the nearest road (carriageway) straight in front of it within
25 m; failing that the nearest street or path; failing that the wall turned most towards the nearest road, so
every house gets a door. The door fills the middle 60 % of a ground-storey bay on that wall, and the facade round
it is one notched polygon, so corners and eaves keep only their end vertices. The building's storeys (and a
shop's band) count from the ground at that front wall, not its lowest corner. Shops keep shopfronts only on walls
facing a street. The pavement runs up to a frontage (any shop, or a building within 4 m of a main road's
pavement) across a gap under 6 m, kept near both. Facing uses the street surfaces before they are cut to the
region, so a road across a seam counts. Why: the reviewer measured 82 % of doors making T-junctions at corners,
366 doors buried over 0.5 m on slopes, and doors lost or misplaced near seams; a town centre has no grass strip
between pavement and shops. Rejected: doors facing the nearest path first (it put 148 doors on a back path).

## D25: Tree crowns are cut-out foliage cards; conifers are the crowns LIDAR cannot see through
2026-12-07. Crowns are double-sided cards with procedural RGBA leaf or needle sprays (glTF alphaMode MASK;
Interchange imports them as instances of its MI_Default_Mask_DS), not solid meshes: broadleaf crowns are ~76 cards
in an ellipsoid shell, conifers 11 drooping tiers in a cone. A tree is a conifer when under 30% of its crown cells
let the last return into the crown's lower half: the EA survey is leaf-off (in most crowns the pulses reach the
ground), so a crown that stops them is evergreen, and evergreens in these gardens are nearly all conifers.
Why: solid crowns were black underneath in shade (#0024). Rejected: a two-sided foliage material authored in
Unreal (needs a hand-made material asset; the glTF route keeps everything generated); classifying by crown shape
(cone vs dome at 1 m LIDAR did not separate the groups). Consequence: holly, laurel and other evergreen broadleaves
are drawn as conifers; a leaf-on survey would make every tree a conifer, so revisit if the source data changes.

## D26: Crowns get a generated Two Sided Foliage material, no distance-field lighting; the sky light is 2.0
2026-12-07. Refines D25. The importer builds `/Game/Vuckfield/Materials/M_Foliage` in Python each run (masked,
two-sided, MSM_TWO_SIDED_FOLIAGE, subsurface = leaf colour x yellow-green) and puts every crown on an instance of it
with its imported texture; crown instance components have affect_distance_field_lighting off; the sky light runs at
2.0 with a ground-bounce lower hemisphere. The verifier checks the material and the distance-field flag on every
crown. Why: cards alone left 73-97 % of under-crown pixels below 25/255; a lighting experiment (variants shot in one
level) showed the crowns' solid mesh distance fields made Lumen treat each crown as opaque (median luminance 2 ->
15 with them off, 31 with the brighter sky). D25 rejected an Unreal material as hand-made; generated in Python it is
not. Consequence: all shadows are a little lighter (sunlit grass 139 -> 149, shade lifted); crowns do not occlude
distance-field AO or Lumen, so the ground under a tree is lit by the sky as if the crown were thinner.

## D27: A roof no single shape fits is several wings, fitted to the LIDAR; the highest wing wins
2026-12-07. A building whose best single roof misses the LIDAR by more than 0.2 m (rms, residuals capped at 1 m)
is fitted as wings (`pipeline/vuckfield/wings.py`): simple roofs (gabled either way, hipped, flat, lean-to) over
rectangles in the footprint's frame. Hypotheses are every footprint strip between 1 m cut lines, boxed tight to the
footprint; a beam search picks the set whose upper envelope fits best with a penalty per wing (10 % of the single
roof's squared error, 4-15 m^2; lean-tos 1.5x); ridge ends then slide along their ridges and redundant wings go.
It is kept only if it leaves at most 70 % of the single roof's squared error. Geometry is the envelope of the wings
cut into faces on one noded network, with plain walls where one wing stands above another (watertight). Lean-to
roofs also join the single shapes (they must beat a gable by 20 %). Why: one ridge per building drew L and T plans,
cross gables, extensions and The Highlands as one gable at LIDAR percentiles (#0008). Rejected, each prototyped on
the real LIDAR: a strip partition (it cannot represent overlapping wings, so a cross gable became flat cells);
ridge lines found in the LIDAR (too noisy at 1 m); roof planes by slope direction (readable maps, fragile pairing);
plain greedy selection (it took a big averaged lean-to first). Consequence: 26-45 % of buildings get wings
(nursery-lane 128, new-town 231, town-centre 885 of 370 / 600 / 1959); `build all` takes ~100 s (was ~40 s).
Wings cannot be narrower than 3 m or leave a gap under 3 m to the footprint's edge, so details smaller than that
(dormers, porches, chimneys) are not modelled; the 1 m LIDAR cannot place them. Revisit with the EA point cloud.

## D28: Complex roofs, after review: one face network in the wings' frame; LIDAR ground does not vote
2026-12-07. Refines D27. The reviewer failed D27's first version: on real (rotated, not quite square) outlines the
envelope faces left 0.05 mm slivers along the outline, every edge of which became an outer wall (walls drawn three
times, 25 of 128 complex buildings closed), a low wing took the shopfronts off a building, and doors were lost. Now:
the faces come from one network (outline, wing rectangles, ridge and hip lines, lines where two wings' roofs cross,
also for wings that only touch), snapped once in the wings' own frame, where edges meant to coincide do; a wall is
an outer wall only where no face lies beyond its edge; heights within 1 mm are one. The fit no longer lets LIDAR
ground inside an outline vote (it invented wings round oversized outlines); strips end on their cut lines and the
outline's corners are cut lines, so wings meet exactly where the building turns; a lean-to over a pitched wing sits
below its eaves; the flat base stays under the pitched wings' eaves (above them it sliced the foot off every
slope). Why: geometry must be right on real outlines, not only on the synthetic rectangles the first tests used.
A wing's rectangle side running along the outline is grown 5 mm outward (else a strip one snap step wide took one
wing's heights whole: wall fins, tiles on end); lean-tos back to back must meet at the ridge (0.3 m), checked
again after refitting. Consequence: 107 / 204 / 796 of 373 / 600 / 1979 buildings are complex; on all of them no
triangle is drawn twice, no wall stands above the roof, no roof tile stands on end, and every open edge closes
within 1 mm (strictly watertight on 468 rotated synthetic cases); doors as before #0008. Not modelled: a gable
whose ridge is off-centre on its outline (it may fit as a pair of lean-tos, or two wings).

## D29: #0008 is done when footprints are split into wings chosen by their fit to the LIDAR
2026-12-07. The owner accepted D27's wings in place of #0008's "footprints are split by LIDAR roof planes before
fitting": a footprint is split into wings (simple roofs over rectangles) chosen by how well their upper envelope
fits the LIDAR. Why: roof planes found by slope direction were prototyped on the real 1 m LIDAR and paired too
unreliably to build from (D27); the wings fit is what was built, reviewed and passed (D28). The owner could not yet
judge The Highlands against the pub and asked for more work on it, so #0008 stays open on that criterion alone;
the finer data (EA point cloud, 10 cm aerial photos, #0030) is the route to its second gable and dormers.

## D30: Roof wings may stop inside the footprint, come as a pair of gables, and are searched with a diverse beam
2026-12-07. Refines D27/D28. Wing hypotheses also include projecting wings: a strip up to 12 m wide (PROJECT_MAX_M)
from one side of the footprint to a cut line inside it, as a gable whose ridge runs in from that side, a hip, a
flat roof or a lean-to high where it stops (a front gable meeting the main ridge, a rear outshut); and a pair of
equal gables side by side over one box (a double-pile or M roof; one wing's penalty, drawn as two wings meeting in a
valley). The beam keeps at most one of the same shape over nearly the same box (IoU > 0.6), so near copies do not
crowd it; six finalists are refined; a refitted lean-to that breaks D28's rules is dropped rather than losing the
whole set; the best set is chosen among those that pass ACCEPT (a refined set pruned to one roof, which pays no
penalty, no longer wins and then fails). Why: The Highlands' front is two gables side by side stopping at the main
ridge (LIDAR profiles); every earlier hypothesis ran the full depth of the footprint, so the fit drew one wide gable
through the house. Hand-built two gables cut its error by a quarter. Rejected: a wider beam alone (results jumped
between 12 and 24) and the EA point cloud as the fix (1.5 first returns/m^2 on roofs vs the 1 m DSM's 1/m^2: no
new detail, #30). Consequence: fit rms (sample-weighted, capped 1 m) 0.349 / 0.390 / 0.429 -> 0.323 / 0.360 /
0.392; complex roofs 107 / 204 / 796 -> 151 / 259 / 1003 (197 buildings fit better by > 0.1 m, 19 worse, near
ties of the search); no wall drawn twice and no crack on any of them; roof fitting ~3x slower (`build all` ~4 min).
Unreal AUTOMATION PASS on 2c6c6a2.

## D31: Three lanes build in parallel, each a Claude Code session in its own git worktree, all pushing to main
2026-12-07. The owner asked to speed up the build with three agents working on different parts at once. Lanes:
`town` (regions, terrain, roads, water, bridges, seams, the world join; M5), `buildings` (roofs, facades, doors),
`unreal` (`unreal/`; the only lane that runs Unreal on the owner's PC, and the one that records the Unreal check for
everyone). Each lane is a worktree `c:\source\vuckfield-<lane>` on a local branch `lane/<lane>` with its own venv
and `build/`, sharing `data/cache` through a junction (`world-builder/new_lane.ps1`). Each lane keeps its own state
in `world-builder/lanes/<lane>.md`; `STATE.md` becomes the shared index (lanes, Unreal check, owner asks); the
session-start hook prints both by branch. Every lane rebases on `origin/main` and pushes `HEAD:main` after each
working step. Why: one folder shared by three sessions would mix uncommitted edits, `build/` outputs and git's
index (one handoff's `git add -A` would commit another lane's half-done work); one STATE.md rewritten by three
handoffs would conflict every time. Rejected: lane branches merged by pull request (slower, and the owner would
have to merge; trunk-based keeps "push after every working step"); one Unreal run per lane (one PC; runs of 15-25
min would fight). Consequence: expect ~2x pace, not 3x: the PC (a 4 min build per lane, one Unreal run at a time)
and the owner's review are the limits. Shared files (build.py, meshes.py, the manifest, decisions, lessons) take
small commits; a decision-number clash on rebase is resolved by the later lane renumbering.

## D32: The backlog moves to GitHub Issues (D14 carried out)
2026-12-07. The 31 backlog files were ported 1:1 to GitHub Issues on jmadness91/vuckfield (issue #N = item N; the
repo had no issues or PRs), with their labels, roadmap milestones and closed state, plus `lane:town`,
`lane:buildings`, `lane:unreal` labels on the open ones; the files are removed and `check.py` fails if they come
back. Conventions: `world-builder/backlog/README.md`. Why: with three lanes (D31) file-based ids would collide
(two lanes making #32) and a claim would need a merge; issues number themselves, carry a lane label and are
readable and commentable by the owner anywhere. The repo is public, as the backlog files already were.

## D33: M5's fourth region is `harlands` (Ridgewood east); the town fills in densest-and-best-joined first
2026-12-07. The fourth region is `harlands`, E 547800-548600 x N 119500-120700 (0.96 km^2): the Harlands Farm
(Mallard Drive) estate, Eastbourne Road south-east of the Copper Beech care home, Harlands school, Framfield Stream
and Uckfield Community Hospital. Why: an Overpass survey (2026-12-07) of building ways and relations around Uckfield
(lat 50.948-50.992, lon 0.065-0.130: 6,851; the three regions draw 2,952), counted by centroid in candidate boxes,
found it the densest uncovered area (928 buildings, the build's count too; west of the centre, West Park/Rocks Park,
638; north, Manor Park/Ringles Cross, 614; east of the centre, Browns Lane/Hempstead Lane, 581) and the only one
that abuts all three regions (nursery-lane and new-town along E 547800, town-centre along N 120700 for 100 m), so it
fills the world's east side from N 119500 to 120700 and the region east of the centre will abut its north edge; it
is the rest of Ridgewood, where Play starts. Rejected: west of the centre first (adjoins the centre, but one seam
and the A22 bypass; it is next); one larger region (regions stay the unit of work; harlands builds in ~2 min).
Its hospital and school are named only on their grounds in OSM, so a landmark that names a site draws the buildings
standing on it (`build._landmark_hits`), the hospital's six outbuildings included. The 100 m town-centre seam
carries only the hospital's service road, whose route dips outside the box, so it has a viewpoint and the generated
seam tests but no walk. Consequence: the order for the rest of M5, revisited as each lands: west of the centre
(E 546100-546900, N 120700-122000), north of the centre (N 122000-122800), east of the centre (E 547900-548700,
N 120700-122000, abutting town-centre and harlands' north edge), Ridgewood south of N 119500 (nursery-lane and
harlands start there; E 547200-547400 south of N 120150 is not covered either), then the fringes.

## D34: Railways are a ballast bed and rails on the DTM; platforms stand a measured 1.07 m above the track
2026-12-07. #10. `rail.py` draws each running line (railway=rail, light_rail, narrow_gauge, preserved; abandoned,
disused and razed lines are not drawn) as a 3.25 m ballast strip textured with sleepers, 0.10 m above the DTM and
triangulated inside the terrain's own triangles like streets (D23), so the ground never shows through, with two
rails at standard gauge; rail bridges get decks from `bridges.find_decks` (the line crosses the River Uck twice at
Uckfield), closed underneath. A platform line is the platform's centre line: its near edge 1.45 m from the track
centreline and as wide again on the far side (3.5 m at Uckfield; 5 m with no track near; a mapped area as it is),
cut at buildings but not canopies, its top 1.07 m above the DTM at the nearest track point (its deck on a bridge)
and never below the ground under it, with walls into the ground or 2 m deep over a drop, and an underside.
Output `rail.glb`, collision on; LIDAR tree trunks keep off the bed and platforms like roads.
Why 1.07 m: the DTM holds no platforms (filtered as non-ground), while Uckfield's last-return DSM shows the platform
1.05-1.10 m above the DTM at the track; tying the top to the track keeps platform and train in step where shelters
and canopies muddy the DSM. Rejected: fitting each platform to the DSM (canopies read metres high); the UK 915 mm
above our drawn rail head (DTM + 0.26 m), which gives DTM + 1.175 m, 0.1 m above what the LIDAR shows; a fixed 5 m
width about the OSM line (the far 1.5 m floated over ground level, where the DSM sees no platform).
Consequence: rail and platform ways are densified before the OSM shift warp, like roads (D22), so lines crossing a
seam (town-centre's east edge) will meet; untested until a region lies east of it.
Superseded in part by D45 (the bed's 3 cm lift; the platform's coping, surfaces and end ramps).

## D35: Roof materials come from roof colour in the EA's 2009 aerial photos, where the flight reached
2026-12-07. A pitched roof is clay or slate by its colour in the Environment Agency's 10 cm vertical aerial photos
(flown 2009-01-23), not at random (#30). `pipeline/tools/aerial_photos.py` is a one-off per region on a machine
with QGIS (its GDAL reads ECW; pip's cannot): it crops the tile zips (`data/cache/survey/vap_rgb_2009_<tile>.zip`,
fetched through the EA survey search) to `data/cache/<region>/aerial_rgb_2009.tif`, RGB averaged to 25 cm, JPEG,
with a coverage mask (the ECWs are black past the flight, with specks along its edge). The build reads it with
rasterio where present, never downloads it, and refuses a crop that no longer covers the region (remake it after a
bbox change); the CI seed carries it (`sources.OPTIONAL_CACHE_FILES`; CI's cache key follows sources.py, and the
photo tests fail rather than skip offline). `vuckfield/aerial.py` per roof: pixels 0.75 m inside the footprint;
the flight's haze subtracted (HAZE_2009: each band's darkest 0.1 % over all four crops pooled; one flight, one
constant, so a roof's material does not depend on which region holds it); vegetation (green over red and blue)
and shade (under 20) dropped, no answer if under half the footprint is left; the sunlit half's trimmed-mean colour
is clay if (R-B)/(R+G+B) >= 0.008 and it is not pale (<= 140), else slate. Order in `meshes.roof_choice`: flat
roofs felt; an OSM roof:material that fixes the colour (slate, concrete, clay); the photo (it also colours a plain
`roof_tiles` or `tile` tag: the tiles it shows are grey as often as red); that tag's clay; the old per-building pick
(70 % clay). Why: the brief was the colour seen, and the photo's two modes are clear (grey -0.055, brown +0.025
after haze). 96 random roofs judged by eye at 10 cm are a test fixture: the photo agrees on 37 / 39 the eye could
call in the sample that set the threshold and 40 / 42 held out; the 8 outlines that were lawn in 2009 (garden
buildings mapped since) get no answer. Rejected: per-building colours computed once and committed (tied to OSM way
ids and the OSM shift; a re-download or a new building loses them, and the classifier could not be tested in CI);
the 10 cm photo in the seed (25 cm is a sixth of the size, 3.2 MB for all four regions, plenty for a roof's
colour); a haze per region (it moved about 20 of 265 town-centre roofs across the threshold); felt for dark pitched roofs
(in a January photo they are dark grey tiles or roofs in a shadow; felt stays the flat roofs'); ECW read by the
pipeline (no ECW driver in pip's GDAL). Consequences: the 2009 flight covers New Town and the south edge of the town
centre only: 688 roofs decided by the photo (new-town 410 of 600 buildings, town-centre 265 of 1979, nursery-lane
8, harlands 5); among them clay went from 72 % to 42 % (slate 28 % -> 58 %), 362 roofs changed; elsewhere nothing
changed. Paving under an outline in 2009, or an outline off its roof, still reads as a roof colour (the eye could
not call 11 of the 96; the photo answered all of them). Revisit with newer aerial photography (the EA survey lists
none over Uckfield, 2026-12-07), and the default mix outside the photo (the photo suggests about 40-45 % clay).
Superseded in part by D60 (a house sharing its roof with a neighbour takes the group's clearest reading).

## D36: Region-wide meshes stay out of distance-field lighting
2026-12-07. Every region file wider than 100 m (terrain, roads, buildings, water, rail, a landmark road) is placed
with affect_distance_field_lighting off, and the verifier requires it (`verify.wide_files`); small meshes (landmark
buildings, trunks) keep their fields. Why: Unreal gives a mesh's distance field at most 126 voxels a side (the editor
log's "126x126x126 sparse distance field"), about 5 m for a 600 m region file, so distance-field occlusion of the sky
and bounce light read a band along every wall and slope as solid; wherever the sun was blocked, mostly in crown
shadows, walls and banks rendered near black (#29). Found by variants of one view shot in one level
(`unreal/Scripts/experiment.ps1`, new-town roundabout): the gable smudge measured 18 as built, 18 with the sun's
shadows off, 16-18 with crowns or trunks hidden, 84 with the buildings out of distance-field lighting, 95 with terrain,
roads and buildings out; a shaded bank's median 2 -> 51; sunlit walls 218 in every variant. Which consumer of the
fields it is (Lumen, or the sky light's distance-field AO) is not settled: r.Lumen.DiffuseIndirect.Allow=0 and
screen traces off were set but left the whole frame within noise of as built (reviewer), so they say nothing either
way. Rejected: a finer field per mesh
(capped per mesh; a 600 m mesh at 0.3 m voxels would need 2,000 a side); region files split into tiles by the
pipeline (every lane's output format and many more meshes, for an Unreal-only problem); Lumen hardware ray tracing
(SM6 and a full shader rebuild; D13 keeps SM5). Consequences: off-screen buildings and terrain no longer shade the
sky and bounce light, so narrow gaps and undersides are lit a little more than they should be. Revisit with tiles
(M5, World Partition) or hardware ray tracing.

## D37: The horizon is coarse LIDAR ground in rings round the world level, with holes and skirts
2026-12-07. `python -m vuckfield surround` (run by build_headless.ps1) writes `build/world/surround.glb`: grids of
the EA DTM resampled by its own WCS (SCALEFACTOR) at 25 m to 1 km beyond the regions, 100 m to 5 km and 400 m to
15 km, each with a hole where the finer layer is (the regions, then the finer ring); its outline vertices take the
finer layer's edge heights, lowered where a dip lies under a straight 25 / 100 / 400 m ring edge; a skirt hangs from
the finer edge to 1 m below the ring, facing out. Grass-textured, no distance-field lighting (D36), no shadows; the
importer places it in `L_uckfield` only and refuses one made for another version, origin or set of regions. Why:
past the world's edge the sky atmosphere's lower half showed and read as sea (#17). Holes, because rings sunk under
the finer layers by fixed drops still stood up to 3 m above a region and 20 m above the finer ring on real data
(the WCS picks single 1 m pixels, up to 7 m off a cell's mean; a long cell's span sags over a valley; reviewer
2026-12-07), and sinking them far enough left a 2.4 m median ledge at the world's edge; now the ring meets the edge
(median 0.28 m below it, the skirt covering the rest). Rejected: a flat plane (wrong heights at the edge, no hills on
the horizon); OS Terrain 50
(another download and licence for what the EA WCS already serves); waiting for neighbouring regions (the town fills
in, the countryside never will). Consequences: beyond the regions the land is bare grass (no buildings, trees, roads
or fields); the reach stops short of the coast (~21 km south; the DTM has no sea, and a filled gap would draw land);
a separate command, so CI (offline seed) does not build it; region levels have no surround. Revisit when the bare
grass is what stands out, e.g. with OSM landuse or woods on the near ring.

## D38: A gable's ridge may lie anywhere across it and each slope take its own pitch; it is drawn as two lean-tos
2026-12-07. Refines D27/D28 (#31). Besides the plain shapes, the single-roof fit tries a ridge line at every
position (0.25 m apart) at least 1 m inside both the outline and the LIDAR samples, along and across the
footprint, fitting the ridge height and the two pitches by trimmed least squares and choosing the position by the
untrimmed rms (capped at 1 m; trimming would throw away a narrow far slope, so a lean-to would pass for a gable
with its ridge by one eave). It must beat the plain gable or lean-to by 15 % and 3 cm, both pitches 6-60 degrees,
both eaves 2-30 m. It is drawn as two lean-tos that reach the same ridge height (`roofs.ridge_wings`), so they meet
with no step; the roof stays "gabled"/"gabled_x" in the counts. When it is chosen the wings must beat it, not the
plain shapes, by ACCEPT. Why: a gable whose outline is offset from it, a house on a slope or a catslide fitted as
two wings, mostly two lean-tos with eaves ~0.7 m apart and in 40 of 300 a step at the ridge. Rejected: both eaves
level with only the ridge moving (the issue's first idea): #31's own example 449273799 has pitches 0.59 / 0.76
and eaves ~1 m apart in its LIDAR profile, so a level-eave gable fitted it worse than the two lean-tos did and the
wings then took three; the ridge model offered to the wings whether or not the single fit took it (the wings then
lost to a roof that was not drawn: 36 roofs up to 0.3 m worse). Consequences (roof_report, all four regions):
complex roofs 319 / 259 / 150 / 1003 -> 165 / 143 / 87 / 495 (harlands / new-town / nursery-lane / town-centre);
fit rms 0.360 / 0.360 / 0.323 / 0.392 -> 0.346 / 0.345 / 0.299 / 0.379; 473 buildings better by > 0.1 m, none
worse; complex roofs that are just two lean-tos 300 -> 17, ridge steps > 0.3 m 40 -> 10; no triangle drawn twice
and no crack on any of the 2,479 roofs of two or more wings. The Highlands keeps its wings.

## D39: Roofs the 2009 aerial photo does not reach are 45 % clay, as the photo saw, not 70 %
2026-12-07. The owner's choice (#34): a pitched roof with no colour-fixing OSM tag and no answer from the photo
(D35) is clay or slate by the per-building pick at 45 % clay / 55 % slate (`meshes.ROOF_MIX`, was 70 / 30). Why:
where the photo sees them, 42 % of Uckfield's pitched roofs are clay (new-town 50 %, town-centre 28 %), and the
eye agreed with it on 77 of 81 roofs, so the old 70 % (an early guess at "Ridgewood estates") drew too many red
roofs over the 3,747 buildings it decides. Rejected: a mix per area (the photo samples only New Town and the south
edge of the centre; nothing to set Ridgewood, harlands or west-park by); keeping 70 %. Consequence: clay roofs in
the five regions 2,924 -> 1,995 of 4,517 buildings (65 % -> 44 %), slate 1,548 -> 2,477; felt (flat roofs) 45 as
before; the pick is still by way id, so a building keeps its roof across rebuilds unless it crosses the new cut.
Revisit if newer aerial photography covers the rest of the town.
Superseded in part by D60 (houses sharing one roof take one draw, from the group's lowest id).

## D40: A region's edge stays off buildings; fits that look past an edge read the raw DTM there
2026-12-07. Two rules from west-park's review (#32). (1) A region edge follows D33's grid unless the grid line cuts
a built-up estate; then it moves to the nearest line that crosses no building. West-park's south edge is N 120500,
not 120700: N 120700 cut Bellbrook Industrial Estate (a warehouse hung 43 m past the edge, beyond the terrain, and
6 buildings south of it were drawn by no region); N 120500 crosses none. Its south-east corner (E 546900, N
120500-120700) abuts nothing yet. (2) River levels (water.Profile) and bridge abutments (bridges.find_decks) are
fitted on `meshes.GroundBeyond`: the drawn surface inside the region, the raw DTM up to 60 m past it (it is fetched
with a 64 m margin), and no further. The drawn surface only repeats its edge out there: west-park's River Uck was
fitted on 2 km of clamped readings and floated 1.5 m, stepping 1.4 m at the town-centre seam (town-centre's own
reach was flat for the same reason), and Rocks Road's deck over the A22 ended 3.4 m low at the west edge. Rejected:
fitting a river on the whole OSM way from a wider DTM download (more data per region for every river; the 60 m
reach already puts both neighbours on the same LIDAR near their seam). Consequence: a water seam test
(test_world.py); every region with a river or a bridge near an edge was rebuilt.
Superseded in part by D41 (past the edge: the region's own grid carried on over the DTM, not the raw DTM) and D43
(a river's level is pinned where it crosses a seam).

## D41: A building past the world's edge stands on ground its region draws there, on its own grid carried on
2026-12-07. #20. A region draws a building by its raw centroid (D21), so 31 buildings on the world's outer edge hung
up to 8 m past the terrain, their walls stopping at the edge's height (the drawn surface repeats its edge). Now
`meshes.apron_cells` picks the cells of the region's 2 m grid carried on past its edge that lie under such a
building's outside part or within 2 m of it, and not in any world region; `terrain.glb` draws them with the grid
(sharing its edge vertices, so no crack), and buildings stand on `GroundBeyond`, whose ground past the edge is now
that same carried-on grid, not the raw 1 m DTM (D40): it is exactly what a neighbour on the grid draws there, so
a building over a seam stands on its neighbour's terrain and fits that look past an edge (rivers, decks) read the
neighbour's own heights. The manifest lists the apron's patches (`terrain_apron`), and `world.build` refuses a
region whose apron lies in a region added since. Why: the building stays whole, at Nursery Lane where Play starts
too. Rejected: dropping edge buildings (31 gaps along the world's edge, 9 at Nursery Lane); clipping them (open
walls); relying on the surround (D37): region levels have none, and its 25 m ring sags under a 5 m overhang.
Consequences: adding a region makes its neighbours' aprons stale, like their shifts (D22): rebuild them. In
`L_uckfield` an apron lies over the surround's first ring, which may show through it where the two cross; where
the ring is lower (up to 2.55 m), a 3 m skirt round the apron's open edge hides the gap. A building's base is the
lowest ground along its walls (1 m steps), not at its corners. The ground beyond stops where the DTM raster does
(nursery-lane's old cache reaches 10 m, so 8 m there).

## D42: Free-ridge gables must look like roofs: pitches within 20 degrees, eaves within 1.5 m and above 2.5 m
2026-12-07. Refines D38 after its review. A ridge roof is now considered only if both slopes are 12-60 degrees and
within 20 of each other, both eaves are above 2.5 m and within 1.5 m of each other, the rise is within 8 m, and
each slope stands on at least a tenth of the samples (at least 6); a roof judged flat never offers its ridge to the
wings, and the percentile fallback drops it. The manifest counts them (`roof_free_ridge_gables`), since they stay
"gabled" in `roof_shapes`. Why: the reviewer refitted every building with and without the ridge model and found
what the rms hid: 15 roofs pairing a slope under 10 degrees with one over 40 (a house drawn at 7 and 55 degrees,
eaves 7.7 / 2.1 m), 111 eaves below 2.5 m (32 on the 2 m floor), 55 former plain gables with eaves over 1.5 m
apart, 6 roofs drawn with more rise than the 8 m Roof.rise recorded. D38's "none worse" held only at its 0.1 m
cut, and its "~1,400 reshaped" was 1,585 in four regions. Now (all five regions): 1,711 ridge roofs, of which 818
were plain gables and 880 complex; none of those faults remain (0 pitch pairs over 20 degrees apart, 0 eaves under
2.5 m, 0 eave gaps over 1.5 m, 0 rise over 8 m). roof_report against before D38 (four regions): complex roofs
319 / 259 / 150 / 1003 -> 170 / 148 / 94 / 560; rms 0.360 / 0.360 / 0.323 / 0.392 -> 0.348 / 0.349 / 0.301 /
0.382; 419 buildings better by > 0.1 m; 159 worse at all, 17 by > 0.05 m, the worst by 0.074 m (complex roofs
whose wings beat the ridge roof, but not by ACCEPT's 30 %; one roof where there were wings); two-lean-to complex
roofs 300 -> 25, ridge steps 40 -> 12; defects 0 on 2,774 roofs of two or more wings (five regions). A step at the
ridge cannot occur (both halves share one ridge height) and `defects` would not see one (a step gets a wall).

## D43: Decks are cut exactly on the region's edge; a river's level is pinned where it crosses a seam
2026-12-07. #28, #37. (1) A bridge on a deck is drawn whole, on `GroundBeyond` past the edge (both neighbours read
the same grid there, D41), and its ribbon and slab are then cut exactly on the region's edge (trimesh plane slices,
UVs carried), with a cap on the cut; at a seam the two caps meet back to back inside the joined slab. Before, a
deck was clipped on its centreline and ended square, so on a slanted seam half its end fell short and half
crossed. (2) Where a waterway crosses a seam with a world neighbour (`world.seams`), its level is pinned to the
median reading at up to 10 stations (2 m) either side of the crossing, as many on each side, placed from the
crossing; each stretch between pins is fitted never-rising on its own, between the pins' levels. The River Uck at
town-centre|west-park went from 14.89 / 15.03 m to 14.808 m on both sides, every shared vertex equal. Why: each
region fits its river over its own reach, so a bad reading one sees and the other does not sets different levels
at the seam. Rejected: one fit over both regions' reaches (each region has only its own DTM, 64 m past its edge);
pins at every edge (the review found outer-edge pins taking a culvert's or a road's height and raising Framfield
Stream 0.37-0.41 m: nothing has to meet there); outlier rejection alone (it narrows the step, it does not close
it). Consequences: both sides compute the same pin only if both reach 20 m past the seam (not nursery-lane's 8 m,
D41), the river crosses no other seam upstream at a lower level, and both read its flow the same way (a river
meandering over one seam can be judged to flow opposite ways by the two regions' clipped lines; 0.22 m in a
synthetic case); a deck agrees across a seam only if both
regions see both its abutments within GroundBeyond's 60 m (the longest real deck is 48.7 m). Rail is still cut
the old way (#39). Supersedes D40's river-level rule in part.

## D44: Outlines the 2020 point cloud shows are wrong are redrawn from its building class, conservatively
2026-12-07. The owner's choice on #18 (The Highlands), extended by the owner to every building: the pipeline checks
each OSM outline against the EA's 2020 point cloud and redraws the ones it shows are wrong. `tools/point_classes.py`
(laspy; a one-off per region like the photo crops, D35; the add-region skill runs it) bins the point cloud into
`data/cache/<region>/point_classes_2020.tif`: 0.5 m cells, points per cell classed building (6), low (ground and
low/medium vegetation 2-4, all within ~2 m of the ground), canopy (5) and unclassified (1, nearly all raised). It is
carried in the CI seed; the build reads it and never downloads LAZ. `vuckfield/outlines.py` labels each cell over
a 1 m disc: BUILDING (building returns at least as many as low ones), OPEN (low returns outnumber building and
unclassified ones together), HIDDEN (canopy only: a roof could be under it), UNKNOWN. An outline is redrawn only if
the point cloud sees it (30 % BUILDING; else built since 2020, glass, a carport: left), OPEN ground lies more than
1 m inside it over 10 m^2 and 10 % of its area, and it touches no other building (the building class does not split
terraces). The new outline is the old one less its OPEN cells, plus BUILDING cells nearer to it than to any other
outline, in parts that meet it along 3 m and end within 12 m; opened and closed at 1 m, squared to the old
outline's axes (or its own, if that fits closer; slanted corners under 7 m cut square), snapped to its sides within
0.75 m. It is rejected (OSM kept, listed in the manifest's `outlines.left` with why) if it will not square, comes
apart into two blocks when shrunk 1.5 m, overlaps another outline or a carriageway it did not stand on by 1 m^2,
overlaps the old outline by less than half the smaller, adds over 60 % or is under half or over twice its area, is
under 75 % BUILDING, or clashes with another redraw. The way keeps its id and tags; ownership stays with the raw
centroid (D21) and the shift is estimated on OSM as before (D9); every building in a region's download is checked,
so both regions at a seam agree. Why: The Highlands' outline runs 2-8 m north over its garden (ground and shrubs at
0.5-1.5 m) and misses its south-east wing. The first version was failed by the reviewer: it ignored unclassified
returns (roof edges at 3-5 m counted as ground, so houses in a row were halved), took in separate blocks joined by
a neck or running on past its window, drew staircases when squaring failed, and stood three outlines on service
roads; all are now rules above, and half its 81 redraws went. Rejected: editing OSM (the owner chose the override);
a per-building shift (cannot trim an oversized outline or add a wing); everything not building-class as not
building (trims roofs under evergreens); growing every outline to the building class (most houses have unmapped
extensions joined to them). Consequences (six regions, 5,412 outlines): 47 redrawn (harlands 1, new-town 2,
nursery-lane 3, ringles-cross 15, town-centre 19, west-park 7), 10,235 -> 8,301 m^2 (3,249 removed, 1,314 added);
39 left for shared walls and 27 rejected (#41); 200 not seen (123 in harlands: the Mallard Drive estate was built
after the flight). Roofs over the redrawn outlines now stand on roof (cover 0.83-0.99 -> 1.00), their rms better in
every region (town-centre 0.47 -> 0.35 m), 28 better by > 0.1 m, 1 worse (ringles-cross 461011502, 0.35 -> 0.50);
defects 0. The Highlands: 475 -> 544 m^2, north strip gone, south-east wing a flat roof at 3.7 m; its main roof and
its two front wings now fit as hips, not gables (D30's pair): for the owner's eye. A building rebuilt or extended
since January 2020 may be trimmed to its 2020 shape. Revisit with a newer point cloud, and for terraces and
rejected redraws (#41).
Superseded in part by D48 (The Highlands' front wings are gables again) and D49 (outlines offset with their
neighbours are left; the seam sentence holds within about 35 m).
Superseded in part by D59 (outlines that touch are judged together, keeping their shared walls).

## D45: A platform reads by its edge: coping strip, tarmac, brick face, ramps at its ends; the bed sits at a road's lift
2026-12-07. #10, after the owner saw the Unreal screenshots: the platform read as a thick, pale, angular slab, its
west end met the High Street footway with a bare 1 m wall, and the track and rails barely showed. (1) The top is
tarmac; its first 1.2 m from the track edge is a coping strip (`platform_edge`: white edge line, concrete coping with
joints, buff tactile paving, yellow line), u across from the edge and v along the joined track; the walls are brick
under the coping's 0.12 m face (`platform_wall`, one 2.5 m tile down, so the face is always at the top). (2) Each end
of a platform line that the drawn platform reaches ramps down: at 1:12 (the steepest step-free ramp) from 2 cm above
the paving where any highway comes within 2 m of the end, else at 1:8 (a platform end ramp) to 5 cm above the
ground; no ramp where the end is outside the region, cut away by a building, or more than 1.5 m above its ground
(over a drop). Uckfield gets an access ramp at the High Street end and an end ramp at the east end. (3) The bed is
drawn at a road's 3 cm lift (was 10 cm), so the rail head is 0.19 m above the DTM and the top, still 1.07 m above
the DTM at the track where the DSM shows it (D34), is 0.88 m above the rail head (was 0.81 m): inside the UK's
915 mm +0/-50 mm. Rail heads are their own bright material over rusty sides; sleepers are paler, with dark clips.
Why: a UK platform reads by its edge markings, dark surface and brick face, not as a block; a footway meets a
platform on a ramp. Rejected: 915 mm over the drawn rail head (with the 3 cm bed, DTM + 1.105 m: 0.035 m further
above the DSM, which already reads 0.03-0.06 m below the drawn top where it sees the platform well); steps at the west end (Uckfield's station is
step-free, and the DSM shows the footway rising to the platform); ramping wherever a footway touches a platform's
side (only a line's ends ramp). Consequences: rail.glb has 8 material slots (was 6). The DSM check samples ten points
per triangle: one point per triangle read E 547430-547500 as +0.08 m before and +0.15 m on the new
triangulation; ten points per triangle read +0.17 m, so `WELL_SEEN` stops at E 547430 and #35 covers E 547430-547550. The west
ramp's foot is up to 0.4 m below the DSM: the footway, on the DTM, dips there where the real one rises.
Superseded in part by D46 (the bed's lift, the rail head reference, walls, ramps' feet, the coping's edge).

## D46: A platform's walls hang from its drawn top, which stands over the drawn near rail; ramps follow the ground
2026-12-07. Refines D45 after its review (FAIL), which measured each of these at Uckfield. (1) Walls are drawn under
every outline edge of the conformed top (the edges only one face uses), so they follow it ramps and all; they had
run straight between outline corners up to 26 m apart and missed the ramps by up to 0.23 m (slits under the coping at
the east end; a 16 cm fin where the High Street footway meets the west ramp). The underside is concrete (`render`),
so the wall texture's coping face is only ever at a wall's top. (2) The top stands PLATFORM_ABOVE_RAIL_M = 0.89 m
above the near rail's head as drawn (the ground under that rail, or its deck), not 1.07 m above the DTM at the
centreline: each rail is draped on the DTM where it lies, up to 0.2 m higher under the near rail, so 37 % of the
edge stood under 0.865 m. (3) A ramp's foot follows the ground across its whole width (the DTM falls 0.68 m across
Uckfield's west end), and a platform stands at least 2 cm above any paving drawn on the ground under it (a highway's
width, a road's pavements too). (4) The bed sits 2 cm above the DTM, 1 cm under a carriageway, so a level crossing's
road lies over it and the rails show through; at 3 cm the two were coplanar (Hempstead Lane's crossing). (5) The
coping strip runs in from the platform's actual edge along the track (outline edges within 2.45 m of a track and
within 25 degrees of it), not from 1.45 m: Uckfield's east end stands 1.5-1.74 m off. (6) An end ramps only where no
more platform lies within 2 m past it (a split way, an area); an end past the region's edge ramps on the ground
there, so both sides of a seam draw the same ramp; access is a highway on the ground (no bridge, tunnel or layer).
Rail sides now start at the head's edges (a 2 cm slit showed under the bright head). Why: each was a measured fault.
Rejected: segmentising the outline (walls still miss where the top's triangles kink); levelling the rails across
the bed (the bed follows the DTM, so a level rail floats over it or sinks into it).


## D47: The Unreal check re-checks only what changed since the last passing run; `-Rebuild` stays the full check
2026-12-07. `unreal\Scripts\build_headless.ps1 -Changed` (`unreal/Scripts/check_plan.py`) fingerprints what Unreal
imports: per region its manifest (less `built_at`) and every file the importer loads; the world's manifest and
surround. It compares them with `unreal/Saved/Vuckfield/verified.json`, which only a complete passing run writes.
A region whose fingerprint matches and whose level exists is carried over, with the commit it was verified on. A
changed region is re-checked in its own level: import, verify, screenshots, and the walks that are not legs of a
world walk; its legs are walked only in `L_uckfield`. The world level is rebuilt, with every viewpoint and walk,
whenever anything changed; if nothing changed, no editor starts. Before the editor starts, the record forgets what
the run will rebuild, so a failed or killed run leaves those levels unvouched for. Imports are reused from the exact
meshes a passing run recorded for each content-hash folder, and the world reuses what the region levels imported in
the same session (full runs too). Pipeline builds run 3 at a time, after every region's OSM shift is settled. They
are skipped when the committed pipeline trees, `data/cache` and the venv's packages are those `build/` was made
from. A change on the Unreal side (`unreal/Config`, `Content/Python`, the uproject, `build_headless.*`,
`check_plan.py`) or to the engine makes it a full check with fresh imports, as `-Rebuild` always is. Why: a full
check of six regions took 42 min: pipeline 9; Unreal 33 (region levels 5.5, world level 4.9, screenshots 7.7, region
walks 7.7, world walks 6.4). Lanes push output-changing commits every hour or two, while a commit touching one region
leaves the others' imports, screenshots and walks the same: 316b726's screenshots of unchanged regions differed
from c309a4b's by 0.2 of 255. Rejected: choosing regions from git diffs (only a build shows what a commit changes;
the buildings lane's code changes every region); skipping the world walks (the world is what the owner plays);
faster walks (time dilation above 3 changes the test). A review found, before first use, that a failed run then
reverted read as "as verified", and that a partial `-Rebuild` marked regions it had not built as current; hence
`begin`, and recording only regions built from those inputs. Consequences: STATE's "Unreal check" says, per run,
which regions were re-checked and which were carried over from which commit. A carried region's own walks are not
re-run (its outputs are identical). Builds from the editor's menu bypass the record. Any lane's download into the
shared cache makes the next `-Changed` rebuild every region. Revisit with World Partition (M5).
Superseded in part by D57 (the world level's walks and viewpoints).
Superseded in part by D89 (walk speed in a full check: 5x first, 3x stays the test).

## D48: A roof wing may end at a wall the LIDAR shows inside the footprint; such wings only add to the search
2026-12-07. Refines D27/D30 (#8; second review of D44). Wing hypotheses also start at a wall inside the footprint.
Along a narrow strip's ridge line (a pair of gables: both ridge lines, within 1 m of each other), the LIDAR climbing
2 m within 1.5 m marks a wall: that is steeper than a roof's slope (a 45-degree slope, blurred by the 1 m LIDAR,
climbs about 1.5 m). It must also climb 1 m just inside both sides of the strip, as a wall runs across the whole wing.
From it a gable, a pair of gables or a hip runs to each cut line on the high side (`wings._wall_boxes`), and least
squares chooses among them as among all boxes. The search runs without these boxes and again with them, and both
runs' finalists are refined, so no building's chosen set costs more for them. Why: D44 redrew The Highlands' outline,
and its two front gables then fitted as two hips (rms 0.460; 0.451 for the gables on D44's first, near-identical
outline), though its LIDAR shows gable ends (the ridge line steps 4.7 -> 7.1 m within 1 m). The gables stand up from
the single-storey front and stop at the main ridge, so their box is inside the footprint at both ends. Every
hypothesis started at a footprint side, and the one running on over the front fitted badly until refined, so the
beam dropped it (rank 55 of the sets seen). Built by hand and refined, the gables beat the hips (total 226 against
244). Rejected: a wider beam or more finalists (D30: results jumped); every box between two cut lines (some 10x the
hypotheses); gables only (a hip whose eaves stand 2 m over the lower roof shows the same wall); a preference for gable
ends in the cost (given the right box, least squares already prefers them); one search with the new boxes in it (a
beam is not monotone: on nursery-lane 4 roofs fitted worse by > 0.05 m and one lost its wings). Consequences: The
Highlands fits its two front gables on OSM's outline, on D44's first one and on the one drawn now (rms 0.539 / 0.451 /
0.460 -> 0.523 / 0.452 / 0.457). roof_report on the six regions, same outlines: 751 of 5,258 roofs change, 487 fit
better by > 0.05 m (224 by > 0.1), 22 worse at all, 9 by > 0.02 m, the worst by 0.085 m (near ties: a set with fewer
wings costs less in all); complex roofs 1,213 -> 1,579, none lost; rms 0.344 -> 0.332 (sample-weighted), better in
every region; defects 0 on 3,571 roofs of several wings. Roof fitting is ~1.5x slower (new-town 45 -> 68 s): it runs
two searches.
Superseded in part by D50 (a wall must stand a wing's width inside the footprint; its numbers are D50's).

## D49: An outline a short shift puts right, as it does its neighbours, is offset, not wrong; missing point classes are said
2026-12-07. Revises D44 after its second review.
(1) Some outlines the point cloud shows wrong are left as OSM draws them, with the verdict `offset` and the shift
(`shift_m`, east and north) in the manifest's `outlines.left`. That happens when two things hold:
- a shift of at most 3 m makes the outline right as drawn: no OPEN ground deeper than 1 m over D44's evidence
  threshold, and at least 75 % BUILDING;
- at least half of its neighbours within 15 m that the point cloud sees (one at least) would stand 0.05 more on
  BUILDING moved by the same shift.
Why: on a ringles-cross estate (461011479-461011514) D44 redrew 9 houses, each moved 1.3-3.2 m south. Their neighbours
were offset alike (best shift 2.5-3.0 m south; building share 0.64-0.71 -> 0.90-0.98 when moved) but stayed, being
under the evidence threshold, so houses stepped 2.5 m apart along the frontage. A shared local offset is an alignment
error (#43, the town lane's), not the outline's.
Rejected:
- offset whenever a shift alone makes the outline right: The Highlands, moved 3 m off its garden, passes, but its
  neighbours sit where they should, so it stays redrawn;
- offset only where the redraw is a translation of OSM's outline: redraws change shape too, and even the estate's
  leave 10-47 % after the best shift;
- requiring that the shift leave no wing to add: four of the estate's houses have unmapped extensions and would
  still step;
- neighbours within 30 m: both sides of a street vote, and on that estate they want opposite shifts.
(2) A missing `point_classes_2020.tif` is said on stderr for every region (the build carries on with OSM's
outlines) and is an error under VUCKFIELD_OFFLINE=1 (CI). `tools/roof_report.py` refuses stale point classes as the
build does. The add-region skill now bins the point cloud before the first build: it came after the Unreal check,
so a new region's outlines changed after it.
(3) D44's "both regions at a seam agree" holds within about 35 m of the seam: OSM is downloaded 50 m past a region,
and a check looks 13-15 m round an outline. Further out a region may judge a building differently from its owner,
which alone draws it (D21).
Consequences (six regions):
- verdicts: redrawn 47 -> 33; offset 31 (14 were redrawn, 12 shared walls, 5 rejected); shared walls 39 -> 27;
  rejected 27 -> 22;
- The Highlands, Buckswood Grange, Holy Cross and town-centre 424171404 stay redrawn;
- ringles-cross 532763616 (2.7 m^2 within 2 m of a carriageway) and 464200419 (door 11 m off) are now offsets;
- doors that moved > 10 m on the redraws that remain face the same road or a public one (Scout Hut: Rocks Road);
- the 14 owned outlines handed back to OSM fit their roofs worse until #43 aligns them: cover 1.00 -> 0.91, rms mean
  0.35 -> 0.41 (worst: ringles-cross 461011506, 0.17 -> 0.46). The roof is sampled within 1 m of the outline (D10),
  not at its recorded shift.
Superseded in part by D50 (only a would-be redraw becomes an offset; its numbers are D50's).

## D50: Review of D48/D49: a wall must stand a wing's width inside the footprint; an offset only replaces a redraw
2026-12-07. Refines D48 and D49 after their review (FAIL).
(1) D48's wall test mostly fired on buildings' own outer walls. 85-92 % of the walls it found lay within 1.5 m of the
footprint's edge on their low side (eave blur, outlines over gardens). The wings it started there ended 0.3-2.9 m
inside the outline, with the flat base filling the gap: a ledge, typically 1 m wide, with a 0.6-1 m step up. It lay
in the 1 m rim the fit never samples, so neither rms nor `defects` saw it. Ledged roofs went 3 -> 44 (nursery-lane),
8 -> 57 (new-town) and 17 -> 99 (ringles-cross), and most of D48's "487 better" was this. Now the lower roof in front
of a wall must be a wing wide (MIN_WING_M, 3 m), as `_sliver` already asks of a refined end; a wall nearer the edge is
the edge itself, which wings from the side cover.
(2) D49's offset test ran before the shared-wall and redraw checks, so 12 shared-wall and 5 rejected outlines were
relabelled `offset`, their geometry unchanged, and left #41's queue. Now only a would-be redraw can become an offset.
`Check.bad` counts offsets, and a real-data test keeps the ringles-cross estate in line.
Why: the wall boxes were meant for walls inside a footprint (The Highlands' front), not for its rim. Rejected: a cost
term for ledges (the rim's samples are what the 1 m inset leaves out on purpose: eaves, gutters and ground blur
there).
Consequences:
- roof_report on the six regions, same outlines: 55 of 5,258 roofs change, 14 fit better by > 0.05 m, 2 worse at
  all (the worst by 0.033 m); complex roofs 1,203 -> 1,206, none lost; rms 0.344 -> 0.343;
- defects 0 on 3,322 roofs of several wings; ledged roofs 4 / 10 / 20 (3 / 8 / 17 with no wall boxes);
- The Highlands keeps its two front gables (rms 0.457);
- roof fitting ~1.1-1.2x slower;
- outlines: redrawn 33, offset 14 (all formerly redrawn), shared walls 39, rejected 27.
Known and left:
- the 14 offset outlines' roofs fit worse until #43 aligns them: rms mean 0.35 -> 0.47, cover 1.00 -> 0.91 (worst:
  ringles-cross 461011506, 0.17 -> 0.46). The roof is sampled within 1 m of the outline (D10), not at its recorded
  shift (issue #52);
- the 15 m radius is a choice some cases depend on: ringles-cross 464200419, 532763616 and 462613725 are redrawn again
  at 17.5-20 m, and the estate holds at 15-20 m;
- a redraw beside an offset neighbour can still step: town-centre 623918442 beside 623918441, west-park 454735516
  beside 454735518.

## D51: Water is held down to its banks, on the terrain's own triangles
2026-12-08. #44. The water surface is triangulated on the terrain's triangles (`streets.conform`), and at every
vertex it stands at most `BANK_TOL_M` (0.1 m) + `LIFT_M` over the lowest bank within `BANK_REACH_M` (8 m), plus
`BANK_SLOPE` (0.25) per metre from that bank. Banks are the outline's vertices and its crossings of the terrain's
lattice (the 2 m grid lines and SW-NE diagonals), which are exactly the mesh's outline vertices. They are read on
the unclipped outline up to 8 m past the region, on `GroundBeyond`, so both sides of a seam hold their water down
alike. Within a terrain triangle water and ground are both planar, so the bound holds along every edge.
Why: measured, 13 % of the water outline in harlands and hempstead stood more than 0.3 m above the drawn ground,
up to 2.13 m. #44 blamed culverts and road crossings, but the profiles show the cause is the stream itself: a
stream narrower than the 2 m grid is not resolved, the drawn ground along it undulates 0.5-1 m, and the
never-rising level runs through the middle of that, proud in every dip.
Rejected:
- capping each vertex by its own ground: a deep reading mid-river, which is not a bank, would dimple the surface;
- capping each station's level by its cross-section: only fits widened lines, not mapped water areas;
- fitting the level better: under trees the DTM has no water surface along a 2 m stream to fit.
Consequences:
- A stream's surface is no longer never-rising. It follows its banks down into dips and lies under the ground
  over the humps, so a small stream shows in stretches.
- Outline over ground, every region: max 0.25 m (it was 0.5-2.13 m).
- Water triangles: harlands 9,215 -> 12,040, hempstead 12,638 -> 14,844, west-park 11,977 -> 14,509, town-centre
  7,554 -> 9,241, ringles-cross 3,818 -> 5,066, ridgewood 6,532 -> 9,008.
- D43's pins still set the level; held down, both sides of a seam stay equal, because they see the same banks.

## D52: A pavement rises from its kerb no faster than 1:25; a bank the grid draws inside it covers it
2026-12-08. #40. Each paving vertex within `KERB_REACH_M` (3 m) of a carriageway is drawn at most `PAVEMENT_RISE_M`
(0.03 m) plus `PAVEMENT_CROSSFALL` (0.04) per metre above the drawn ground at its kerb. That kerb is the nearest
point of `Streets.roads_near`, on `GroundBeyond`, so seams agree. Where the drawn ground climbs faster, the
terrain covers the pavement's back edge, and a skirt that would hang up into the bank collapses and is dropped.
Why: on Rocks Road the 2 m grid puts the foot of a steep bank inside the 2 m pavement band. A pavement draped on
the terrain's triangles climbed up to a metre into the bank in a sawtooth of paving the owner saw (west-park
`seam-east-rocks-road`). A 0.1 + 0.1/m allowance still left small pale wedges in a render. 0.03 + 1:25 is a
real pavement's crossfall with a little slack.
Rejected: grading the terrain to the street across its width, which is better looking but moves the ground that
buildings, trees, water and the rails stand on, and every seam's shared vertices.
Consequences: the bank's edge on a pavement follows the terrain's triangles, a slight zigzag in plan at ground
level; carriageways are still draped. `test_region_1_roads_never_below_terrain` allows paving under the ground
only beside a kerb.

## D53: A track is level across at the higher of its two rails; at a level crossing the rails are flush with the road
2026-12-08. #49, #51. The bed and both rails take, at each point, the higher of the ground under the two rails at
that chainage (`rail._level`, on `GroundBeyond`, decks included), so the track is level across and neither rail is
buried. Off a deck, the bed's sides run down into the ground, so a level bed over falling ground shows a ballast
shoulder. Where a carriageway crosses on the ground (`rail.level_crossings`), the bed lies 1 cm under the road
(D46) and the rail heads stand `RAIL_FLUSH_M` (1 cm) over it. The platform's near-rail reference (D46) is the same
level. The rails' sides are dark steel and the sleepers weathered concrete; they were brown and near white, and
read as timber in Unreal.
Why: each rail was draped on the DTM where it lay, so a track twisted across its bed by up to 0.59 m (hempstead),
and the heads stood 0.15 m proud of the Hempstead Lane crossing.
Rejected:
- the centreline's ground, which buries the high rail on a cutting side (0.29 m under at hempstead's seam);
- grading the terrain under the bed (as D52);
- raising the road over the rails at a crossing (couples streets to rail heights).
Consequences: where a road crosses at a slant, one rail drops flush before the other, so the level test skips
heads within 3 m of tarmac. Measured over every region: heads level within 0.05 m elsewhere (were 0.67 m in
town-centre and 0.59 m in hempstead).

## D54: Buildings newer than the survey: a house tag is believed up to 3 storeys, a 2020 shell gets the default roof, a clay reading the colour of the open ground round it is no roof
2026-12-08. #59. Ridgewood's Lewes Road estate was built from about 2019. The 2009 photo shows a field there (olive
winter grass), and the 2020 point cloud catches the estate half built. Three rules:
- **A house's height from a tag.** A house the LIDAR does not see is drawn from its tags. A house here means a house
  kind with a footprint under 200 m^2. When its tags say more than 3 storeys (an eave over 8.4 m, or eave and roof
  over 13.4 m), they are not believed, and it takes its kind's default (`roofs.MAX_HOUSE_STOREYS`). Blocks of flats
  and bigger buildings keep their tags. w1495918020 (66 m^2, `building:levels=8`) stood 24.8 m tall on a
  two-storey estate; it is now 5.0 m to the eave, pitched.
- **2020 shells.** A house the point cloud does not see (outlines verdict `not-seen`) that the LIDAR shows flat at
  4 m or more is a shell: walls up, no roof yet. `fit_roof(..., seen=False)` returns None, so it takes the default
  roof. Low flat roofs the point cloud does not see (a carport at 2 m, a shed) keep their fit. This changes 59 and
  61 Trefoil Way and 24 Red Clover Road; the rule matches nothing else in eight regions.
- **Photo colours.** A clay reading (D35) is dropped when the open ground round the outline matches it: the ground
  1.5-6 m out, every outline left out, read where the flight covers it. That ground must be at least 15 % neither
  vegetation nor shade, its sunlit colour at least as warm as earth ((R-B)/(R+G+B) >= 0.03), and within 0.15 of the
  reading (distance over brightness). There is no answer then, and the D39 mix decides. `aerial.roofs_seen` reads
  the ground with every building outline known; `roof_seen` without outlines does not check.
Why: each rule trusted a source older than the building it described.
Rejected:
- red over green as the clay test (the estate reads olive): 54 of new-town's 206 clay readings have R <= G as well;
- comparing photo colours alone, for slate too: 5 % of real roofs are as grey as the paving round them;
- trusting no photo colour where the point cloud does not see the building: 21 of the estate's 44 stood in 2020 and
  were still a field in 2009;
- default roofs for every house the point cloud does not see: 40 of them are pitched in the LIDAR and fit well.
Consequences (eight regions, rebuilt; manifest counts, flat roofs not counted):
- photo colours: ridgewood 41 -> 3 (two older buildings, and Trefoil Way 5, a miss at distance 0.18);
- photo colours: new-town 411 -> 407 and nursery-lane 8 -> 6; other regions unchanged;
- ridgewood: clay roofs 125 -> 104, flat roofs 10 -> 7, heights from the LIDAR 127 -> 124, from tags 8 -> 7;
- roof_report on ridgewood: 127 -> 124 roofs fitted (the three shells take default roofs), rms 0.300 -> 0.300,
  none better or worse by > 0.1 m; defects 0 on 66 roofs of several wings.
Review (FAIL, then fixed):
- the flight's edge cut the ground round 3 estate houses, which then went unchecked;
- a height tag could still draw a house 25-40 m tall through its roof.
Known and left:
- new-town's 4 lost colours are real 2009 roofs beside warm gravel or dug gardens (424502955, 445242959, which the eye
  called clay, 454072569, 454072588). They take the D39 mix now.
- Shells the point cloud does see stay flat: Trefoil Way 53 and 55 at 4.5 m, and 18, 20 and 23-33 at 2.8 m. They stand
  in a row with 59 and 61, which are now pitched (#59).

## D55: No height fog; the red landmark highlights stay
2026-12-08. Owner's calls on #38 and #27/#16.
- **No height fog.** `_spawn_environment` sets the HeightFog's `fog_density` to 0. The horizon is a crisp line
  between the surround's land and the sky, with only the sky atmosphere's own haze. The actor stays, so
  `experiment.ps1`'s `prop:HeightFog...` can still try a fog.
- **The red landmark highlights stay.** #27: a landmark road is highlighted on both sides of every seam (e.g.
  world-level landmarks in `world.json`). #16: the red must read as red, not salmon (`meshes.COLOURS["landmark"]`
  is linear; convert it from sRGB or choose a new value).
Why:
- The dark band below the horizon (#38) is the fog's default inscattering colour (0.447, 0.638, 1.0), not the
  planet. Density 0 removed it (#38 comment, 2026-12-08). The rejected alternative was a brighter fog colour: it also
  removed the band, but made the town milky from the air and hazy at street level.
- The highlights: the owner chose to keep them over dropping them (no reason given).
Consequences:
- Unreal-side, so the next Unreal check is full. Owner pair: the world aerials before and after.
- Revisit fog only if a far view needs depth (a low density with `start_distance` of a few km).
- #27 moves from waiting on the owner to the town lane's queue; #16 to the unreal lane's.

## D56: A track is level at the highest ground across its rails, smoothed along it; off a deck its bed stands on ballast shoulders; at a level crossing each rail sinks to the road along a ramp
2026-12-08. #49, #51; refines D53. Three changes in `rail.py`:
- **Level.** `TrackLevel` reads the track's level by chainage along the whole way, every `CHAIN_STEP_M` (0.25 m)
  from its start, so both sides of a seam read the same: the highest ground across the track within
  `LEVEL_HALF_M` (0.95 m) of its centre, 21 samples, then the highest over `TRACK_SMOOTH_M` (5 m) along it and the
  mean of that, so it never dips under the ground and bends gently. A way reads it along the lines joined to its
  ends too (`_paths`), on a grid of a whole number of steps along the way, so two ways meet at one level. The bed is conformed in three strips split
  `LEVEL_HALF_M` either side of the line: in the middle one it is that level plus `BED_LIFT_M`; outside it, that or
  the ground plus it where the ground is higher (up a cutting's side), so the ground shows through it nowhere and
  no triangle carries a shoulder's ballast over a rail. The rails have a vertex every `RAIL_STEP_M` (0.5 m). The
  platform's near-rail reference (D46) reads the same level.
- **Shoulders.** Off a deck the bed's long sides are ballast shoulders falling `SHOULDER_SLOPE` (1:1.5) square to
  the line, out to `FOOT_M` under the ground, or `SHOULDER_MAX_M` (4 m) out and then down into it. A line's end
  has a wall into the ground, except where another drawn line carries on. Whether the bed spans (a slab
  `BED_DEPTH_M` deep, closed underneath) is decided per point on the way's decks, not per way. Where shoulders end
  against a deck's slab, a concrete triangle (an abutment's wing wall) closes them. The sides are drawn round the
  whole piece (`REACH_M` past the edge), split where the ring crosses the terrain grid's lines and diagonals (the
  bed's own edge vertices; the grid is the world's, so a neighbour splits alike), and cut on the edge.
- **Crossings.** At every chainage where a crossing road covers any of the track's width, each rail sinks until its
  head is `RAIL_FLUSH_M` over the road where it lies, the two at most `MAX_TWIST_M` (4 cm) apart, and the sink
  runs out along a straight ramp `CROSSING_RAMP_M` (8 m) either side. Near a crossing the bed keeps `RAIL_SHOW_M`
  (2 cm) under the lower rail's head where the ground lets it.
Why (reviewer of 7b314bf):
- the ground showed through the bed, 20 m^2 within 0.95 m of the centreline in hempstead (up to 5.5 cm) and
  5 m^2 in town-centre (up to 9 cm), 181/126 m^2 on the shoulders (up to 0.35 m);
- a level bed over falling ground stood on vertical ballast walls, over 0.5 m tall along 131 m of hempstead's
  bed and 41 m of town-centre's, up to 1.14 m;
- any way with a bridge on it drew a slab all along, whose foot stopped 0.8 m under the top, so off the deck its
  low edge hung 0.05-0.34 m over the grass (E 547886-547918);
- at Hempstead Lane each rail dropped 0.08-0.11 m then climbed 0.15-0.21 m within one 2 m ribbon step at the
  road's edge, and the slanting road took one rail flush before the other (a 0.205 m twist).
Review of the first version (2db228e): FAIL, then fixed here:
- between its vertices the bed's triangles ran from a shoulder the ground lifted over the rails: ballast up to 8 cm
  over a head by the platform (town-centre E 547424), over the rail foot by more than 5 cm along 45 m (town-centre)
  and 33 m (hempstead); the level also jumped 0.2 m within 2 m there (the grid smears the platform's edge into the
  track), so the rails' close vertices stood up to 7 cm off the bed's sparse ones;
- the crossing twisted 0.064 m (Hempstead Lane falls 7 cm across the track): now 4 cm, the low rail proud by the rest;
- shoulders ending at a deck stood as open fins over the drop (5.4 m long at hempstead's Uck bridge).
Rejected:
- grading the terrain under the bed (as D52, D53): moves the ground other things stand on, and every seam's
  shared vertices;
- vertical walls kept, the bed widened instead: the bed's texture is one tile across (sleepers 2.6 m);
- both rails at the higher rail's road level in a crossing: the lower rail stood 7 cm proud of Hempstead Lane;
  at the lower one, the higher rail went under the road and only one rail showed.
Consequences (rebuilt town-centre, hempstead; measured on the built meshes):
- the ground over the bed top: hempstead 20 m^2 within 0.95 m of the centreline and 181 m^2 on the shoulders,
  town-centre 5 and 126 m^2 -> none;
- the bed under every rail head (sampled densely): RAIL_HEIGHT_M under it within 2.5 cm away from the crossing
  (town-centre 0.145-0.177 m everywhere); no ballast over a rail's foot by 5 cm more than 13 m from the crossing
  (were 45 m and 33 m of rail); at Hempstead Lane the heads sink into the ballast by design, at least 1 cm over it;
- vertical ballast sides over 0.5 m tall: 137 m (hempstead) and 58 m (town-centre) of bed outline -> 17 m and 10 m,
  all of them slab sides on the Uck bridges' decks; no wall into the ground stands over 0.5 m; shoulders
  3,580 m^2 (hempstead), 1,357 m^2 (town-centre); off a deck no side's foot is over the ground;
- the shoulders meet the bed's edge within 0.8 cm, and the rail meshes share every vertex on the E 547900 seam
  (`test_a_track_meets_itself_across_every_seam`);
- heads level across (each head against the one straight across, reviewer): at most 0.001 m (town-centre) and
  0.024 m (hempstead) away from the crossing, 0.041 m in it (was 0.205 m there);
- Hempstead Lane: the higher rail +0.009 to +0.012 m over the tarmac, the lower +0.034 to +0.043 m (the road falls
  7 cm across the track; the twist is capped). Shaping the road to the rails would make both flush (#51, owner);
- the platform's track edge stands 0.876-0.906 m over the nearest head away from its ramps (UK 0.865-0.915; before,
  15 points over and 15 under). Its top moved median +21 mm, but up to +0.34 m by E 547505 and +0.24 m by E 547424:
  there the 2 m DTM holds a hump up to 0.5 m high and 6 m long at the track's platform side (the platform's edge,
  smeared), which the rails already rode (D53); the smoothing widens it by 2.5 m each way (#64).
Review of 0c1cec9: PASS-WITH-UNVERIFIED.
UNVERIFIED in Unreal.

## D57: In a `-Changed` check the world level re-walks and re-shoots only what is near a change; the rest is carried over
2026-12-08. Refines D47, which rebuilt the world level "with every viewpoint and walk" whenever anything changed.
The world level is still rebuilt and verified (every region placed) and played whenever anything changed. In it,
`check_plan.py plan` now selects:
- **Stale regions:** those the world was not verified with. That is every region re-checked now, for any reason
  (a lost level too), and every region carried over but newer than the world's record. A region's extent is what
  it draws: its box, every mesh's `bounds_local_m`, every crown. It is taken both as built now and as recorded with
  the world (`boxes`), so a shrunk mesh counts where it was.
- **Walks.** A world walk is walked again if its route comes within `WALK_NEAR_M` (50 m) plus `LOST_M` (10 m, how
  far the walker may stray) of a stale region's extent, or its own manifest entry changed, or it is new, or it was
  last walked at another pace (`-WalkPace`; a change of pace alone rebuilds the world level).
- **Viewpoints.** A world viewpoint is shot again if a stale region's extent (grown by 50 m) lies within
  `VIEW_HALF_ANGLE_DEG` (60) either side of its yaw at any distance, or within `VIEW_NEAR_M` (150 m) in any
  direction. 60 degrees covers a 90-degree frame's bottom corners down to a pitch of -30. It is also shot again if
  its own entry changed, or its PNG is gone or is not the one recorded (sha1).
- **The rest is carried over**, each walk and shot with the commit it was verified on (`verified.json`: the
  world's `walks` and `shots`). `build_headless.ps1` names each carried walk and viewpoint after a PASS.
- **Back to every walk and viewpoint** when anything else in the world manifest, the surround or `world.json`
  changed, when the level is gone, or for a record from before D57. A full check (Unreal side, engine, `-Rebuild`)
  does every one, as before.
- `record` refuses a run that left a world walk or viewpoint neither checked nor carried, one that skipped its
  screenshots or walks, and one during which any region's `build/` changed (carried regions too: the world placed
  them).
Why:
- The world level cost about 17 min of every run, whatever changed: 24 shots and 11 walks (14 km at sprint).
- Its walks are most of that, and a commit to one region leaves most routes as they were. On 2db228e's build,
  one region's change re-walks 1-6 of 11 walks (0.9-9.1 km of 14.0; west-park 1, ringles-cross 2, new-town 2,
  nursery-lane 6) and re-shoots 15-22 of 24 viewpoints.
- D47 rejected "skipping the world walks (the world is what the owner plays)". This does not skip them: a walk is
  carried only when nothing within 60 m of its route changed, as a region is carried when its outputs did not.
- What regions draw past their boxes, measured on that build: new-town's terrain 14 m; hempstead's
  `landmark_manor-primary-school` 25 m into town-centre. The extent counts these; the 50 m is on top of them.
Rejected:
- choosing by a walk's legs only: a region's buildings and aprons reach over a seam into routes along it;
- a range limit on views (first 1.5 km): the reviewer found aerials showing a change 1.9-2.5 km off;
- choosing viewpoints by name (`<region>--seam-...`, `aerial`): a seam view looks into its neighbour, which the
  name does not give.
Review (PASS-WITH-NOTES, fixed before main):
- the view range above;
- the margin was not checked against what regions draw, and left out the walker's stray;
- a region re-checked for a lost level had its legs walked nowhere;
- carried shots were not checked against their files;
- pace was not recorded;
- `record` checked only re-checked regions' builds;
- the half-angle was 50, safe only to a pitch of -12;
- the tests could not see a sign error in y or yaw.
Re-review (PASS-WITH-NOTES, fixed): pace alone did not rebuild the world; the daily full check was only a promise;
a mesh without bounds was ignored; carried walks were printed before `record` ran.
Consequences:
- `screenshots\world\` mixes shots from several commits after a partial run; `verified.json`'s world `shots`
  says which. Pair only shots from the same run, or say which commit each came from. Keep `before-<sha>\` as a
  copy of `screenshots\`, never a move.
- STATE's "Unreal check" says how many world walks and viewpoints a run re-did and carried.
- It changes `check_plan.py` and `automation.py`, so the first check after it is full. The partial path first
  runs on the second `-Changed` check after it. It is UNVERIFIED in Unreal until then (`_shoot` keeping carried
  PNGs; playing the world with no walk due, for the spawn check).
- A carried walk is re-walked only when something near it changes, so a margin that is too small would not show
  itself. So a `-Changed` check is full when the last full one is over `FULL_EVERY_H` (24 h) old: every region and
  world walk again, nothing carried (`verified.json`'s `full_date`).
- A region with a mesh that has no `bounds_local_m` counts as near everything.

## D58: The ground under and behind a pavement is graded down to it, by at most 1 m
2026-12-08. #40; supersedes D52's "a bank the grid draws inside it covers it" and its rejected alternative.
`streets.graded` lowers the region's grid (carried past its edge, `GroundBeyond.grid`) before anything is drawn on
it: every vertex of a terrain cell a pavement beside a kerb overlaps (`streets.pavements`: paving within
`KERB_REACH_M` of a carriageway), except one in a carriageway, goes down to the pavement's ground there (D52's cap,
read from the ungraded kerb), or behind the pavement's back edge to `VERGE_M` (0.10 m) over that ground at its nearest
point, never more than `GRADE_MAX_M` (1 m) down. `build.py` plans the streets first, grades, and draws everything
(terrain, water, rail, streets, buildings, trees, walks) on the graded ground; the pavements' kerb heights still come
from the ungraded ground. D52's 1:25 cap on the pavement stays.
Why: with the bank covering it, the pavement's back edge followed the terrain's triangles across the paving, a
sawtooth at walking height on Rocks Road (Unreal pair `town-checklist-20cd5dd\01`, still visible), and 8,757 m^2 of
paving lay under the ground, 2,288 m^2 of it more than 0.3 m, up to 2.75 m (Snatts Road).
Rejected: capping how deep a bank may cover paving (the reviewer's other option): a pavement under 0.3 m of bank is
as hidden as one under 2 m, and the sawtooth stays. Grading without a limit: it would cut 2-3 m notches into the
banks of sunken lanes, where OSM's default pavement probably is not.
Consequences:
- paving under the ground, all eight regions (rebuilt): 8,757 -> 413 m^2; more than 0.3 m under: 2,288 -> 78 m^2.
  Worst: Snatts Road 2.75 -> 1.75 m (the 1 m limit), Castle Rise (harlands) 2.25 -> 1.39 m;
- by region (m^2): harlands 1,217 -> 160, hempstead 1,520 -> 49, new-town 563 -> 4, nursery-lane 779 -> 48,
  ridgewood 182 -> 1, ringles-cross 750 -> 23, town-centre 2,705 -> 69, west-park 1,042 -> 58;
- Rocks Road: the pavements' back edges run clean along the bank in a render (`render_view`), with a verge at most
  one cell wide behind them; UNVERIFIED in Unreal (west-park `seam-east-rocks-road`);
- every region's terrain changes near pavements, and with it what stands on it: manifests' counts are unchanged;
- the heightmap (D12, imported by hand) is still the raw DTM.
Superseded in part by D61 (which corners are lowered, and how far behind the back edge).
Superseded in part by D66 (the pavements' kerb heights come from the street levelled across).

## D59: Touching outlines are judged together, as one; their shared walls stay where OSM draws them
2026-12-08. #41. Revises D44's "it touches no other building". Outlines that touch (nearer than 0.3 m: terraces,
semis, rows of shops), one of which the point cloud shows wrong, are judged as one outline (`outlines._group`):
- their union is checked as D44 and D49 check one outline, with D44's evidence threshold for the strictest wrong
  member. An offset union leaves its wrong members `offset` (D49), as OSM draws them;
- a redrawn union is cut back into its members. Their shared walls stay exactly where OSM draws them: the building
  class cannot split houses, so nothing says where one ends. Changes narrower than 1 m (squaring slivers between
  members whose sides do not line up) are ignored;
- a part added beside the group must be at least half BUILDING (D44's own added parts are 68-100 %). Along two
  members it is cut on their shared wall's line (the stretch nearest it), and each piece joins the one it runs along;
- a member the point cloud does not show wrong on its own is never grown: D44 grows no outline it does not show
  wrong, and most houses have unmapped extensions. A part that runs along it is left out whole, so its neighbour does
  not step out past it. It is trimmed with the rest only where what it loses is open ground (at most 20 % BUILDING;
  D44's own redraws remove at most 18 %), else it keeps OSM's outline;
- the group stays as OSM draws it (verdict `shared-walls`, `why: group: <reason>` in the manifest) if no member shown
  wrong changes, two members overlap, one ends up in two blocks, fails D44's checks or turns unsquare, a slit
  narrower than 1.2 m opens between the group and the buildings round it, or a member clashes with another redraw. A
  wrong outline touching only outlines the point cloud does not judge (not seen, skipped) stays too.
Why: 39 outlines the point cloud shows wrong were left because they touch another building, 35 in the town centre
(Swindells, J&S Accessories, Topps Tiles and Howdens are drawn 3-6 m over their yard). Judged as one, a row is
trimmed and keeps its shared walls.
Rejected:
- moving only a group's outer sides: an added wing or a notch is not a side;
- redrawing each member alone against its share of the building class (the cells nearer to it, as D44 does): a
  shared wall then moves to wherever the two shares meet, and opens a gap or an overlap;
- (first version, review FAIL) growing an ok member with the parts added beside it (460094840 took 17 m^2 of
  extension its own check had not asked for); trimming ok members into their roofs (422954705 lost 6.6 m^2, 36 %
  BUILDING, which left a ledge; 420010942 12 m^2, 32 %); adding parts that were 42 % lawn (422968688) or that ran on
  past an ok neighbour's side (460094940). The rules above came from that review.
Consequences (eight regions, rebuilt; `roof_report` with the roof code unchanged):
- verdicts: shared walls 39 -> 21; redrawn 37 -> 57 (14 members shown wrong, 6 ok members trimmed with them);
  offset 15 -> 19 (4 groups offset with their streets). 20 outlines change: 18 in town-centre, harlands 711624957,
  nursery-lane 430027308;
- the row: Swindells 498 -> 365 m^2, J&S Accessories 520 -> 419, Topps Tiles 667 -> 535, Howdens 1,062 -> 861.
  Their shared walls are OSM's, shortened where the yard was;
- roofs over the changed outlines: cover 0.92 -> 1.00, town-centre rms mean 0.38 -> 0.26; 10 better by > 0.1 m,
  none worse by > 0.1 m. Sample-weighted rms: town-centre 0.377 -> 0.376, nursery-lane 0.295 -> 0.292; roofs
  hiding a higher wing (#61) unchanged;
- ledged roofs (roof_report, D50's test), regressions accepted: town-centre 53 -> 54. 460204931 gains a ledge 0.5 m
  wide, 2.2 m high (a hip's eave at 5.07 m over the base at 2.91 m), and 422968692 one 1.2 m wide but only 0.24 m
  high (eave 7.43 over the base at 7.19); 460094940 loses its 0.94 m ledge. nursery-lane 430027308's one ledge, 1.4 m
  wide and 2.9 m high on OSM's outline (a gable's eave at 7.87 m over the base at 4.94 m), is now two, each 1.4 m
  wide and 1.2 m high (8.41 over 7.22), either side of a gable fitted 1.5 m east of the LIDAR's;
- defects 0 on the roofs of several wings in the three regions that changed (town-centre 1,303, harlands 521,
  nursery-lane 238);
- a group can reach further into a region than D49(3)'s 35 m, so the two sides of a seam can judge a building
  differently further in: ringles-cross 464337301 (43 m inside, ringles-cross draws it) is `offset` there and
  `shared-walls` in hempstead's download (both leave OSM's outline, so nothing drawn differs).
Known and left: the 21 still `shared-walls` (`why` in the manifest: D44's checks 8, not square 7, a member's
building share 2, others 4) and the 31 rejected redraws (#41 stays open for them); clash
resolution is one pass (a group that clashes also rejects the other redraw, though sending the group back alone
would clear it; not seen in real data).

## D60: The houses of a semi or a terrace take one roof material
2026-12-08. #63, the owner's call ("yes, make the semi halves match"). Houses that share one roof take one roof
material (`meshes.roof_choices`). Revises D35 and D39 for them.
Sharing one roof (`meshes.roof_pairs`):
- both are houses (`roofs._is_house`) with pitched roofs, touching along a party wall (within 0.3 m);
- neither is a frontage: no shop point inside it (as for its shopfronts), no shop, amenity, office, craft or tourism
  tag, no name on a `building=yes` (the High Street's shops are `building=yes` under 200 m^2, which `_is_house`
  counts as houses);
- their ridges or their eaves lie within 1 m of each other (a bungalow against a house is two roofs). The ridge too,
  because a complex roof's eave is its lowest wing's, often a flat extension, and the fit can turn one mirrored
  half's gable;
- chains of such pairs (a terrace) are one group.
The group's material is, in order:
- a member's tag that fixes the colour (`roof:material` slate, concrete or clay: the commonest, then the lowest
  id's). A member so tagged keeps its own;
- else the clearest of its members' readings in the 2009 photo (D35): the furthest from the clay line
  (`aerial.WARM`) as a share of the way to that side's mode (-0.055 grey, +0.025 brown). A pale roof (no tile) is
  the least clear;
- else clay, if a member is tagged plain tiles (D35's order for one building);
- else one D39 draw for the whole group, from its lowest id.
In the manifest, source `pair` marks a roof that took its group's material over its own evidence, or from another
member's; a group's own draw stays `default`. `counts.roof_pairs` counts every pair of touching pitched houses
(`touching`) and the pairs the rule groups (`pairs`), each with how many have two materials, choosing alone and as
drawn, and `across_seam`: houses touching a building this region does not draw (D21), which nothing here can match.
Why: each half drew its own material from its own id, so a semi could be half clay and half slate (Trefoil Way 59
and 61 in the unreal lane's check of 20cd5dd). Across the town half the pairs did.
Rejected:
- one material for any touching group: rows of shops and town-centre frontages are separate buildings;
- eaves alone within 1 m (the first version): it left 228 touching pairs apart, 171 of them near-identical halves,
  73 still mismatched (29/31 London Road: eaves 3.18 and 5.33 m from a flat extension, ridges 10.1 and 10.9 m);
- keeping each half's own photo reading where they differ (the first version): one half may have been re-roofed,
  but of the 23 pairs it left apart, the odd reading lay mostly just by the clay line beside a clear one;
- raw distance from the clay line as a reading's clarity (the first version): the modes are asymmetric, so a reading
  at the brown mode lost to a weak grey one (new-town 454490348, harlands 454072478).
The review (FAIL) of the first version found those, and that it matched the High Street's shop rows (51-63 High
Street, seven shops, all slate) and counted mismatches only on its own pairs.
Consequences (eight regions, rebuilt):
- touching pairs of pitched houses (frontages left out): 2,044 in eight regions; with two materials, each choosing
  alone, 1,004 (harlands 149, hempstead 105, new-town 55, nursery-lane 48, ridgewood 35, ringles-cross 259,
  town-centre 328, west-park 25). Now 10, all in the 22 touching pairs the rule does not group (heights more than
  1 m apart at both ridge and eave: a bungalow, an outbuilding, or a misfitted half: 4 of the 10 are near-identical
  halves, e.g. 11/12 Arun Path, one half fitted as a lean-to at its limits). The 2,022 grouped pairs: 993 -> 0;
- sources: 50 roofs take their group's material (`pair`), 21 of them over their own photo reading; clay share
  0.446 -> 0.443 (2,748 -> 2,731 of 6,159 pitched roofs);
- across_seam 28: houses touching a building this region does not draw, with no test on that building. 26 are the
  13 semis split by a seam, each counted from both sides; 2 (Sand Ridge, nursery-lane) touch buildings outside the
  world;
- roof fitting does not change (roof_report compare: every region identical).
Known and left: a pair split by a region seam (`across_seam`) is grouped in neither region, so it can still
mismatch (the first review found 13 such semis, 7 mismatched); a tagged half keeps its tag even if its neighbour's
tag differs.

## D61: Grading spares what else stands on the ground: no road below its lowest point, no path steeper than 1:1 or than it was, the world's edge as it was
2026-12-08. #65. Revises D58's rule of "every vertex of a terrain cell a pavement overlaps". `streets.graded` now
works on the terrain's triangles, not its cells. It lowers only the corners of the triangles that hold a pavement
beside a kerb (`streets.pavements`), and:
- a corner of a triangle that holds carriageway goes no lower than that carriageway's lowest point in the triangle
  was. A road edge that the bank tilted up is levelled; none sags below its own level. D58 lowered the grass
  between two streets on two levels toward the lower street's pavement, and the upper street's edge sank 0.84 m;
- behind a pavement's back edge, a corner goes down toward D58's verge (0.10 m over the pavement's ground) only by
  the share its triangles' pavement needs to show `SHOW_M` (0.05 m) under its top (`_just_enough`);
- no triangle that holds other paving (a path, or paving further than `KERB_REACH_M` from a carriageway) ends up
  steeper than `PATH_SLOPE_MAX` (1:1) or than it was. A triangle that is too steep takes back the same share of
  each corner's lowering (`_no_steeper`), for at most `PATH_ROUNDS` (8) rounds. A vertex then depends only on
  triangles within 23 m, which both regions at a seam see (`REACH_M`, 30 m), so seams grade alike by construction;
- a vertex that is not strictly inside the world's regions stays as it was. `build.py` now computes the world's
  area before grading. The surround meets the world's edge at the ungraded heights (D41).
Why: D58 graded whole cells all the way to the verge. It tilted paths that share a cell with a pavement (up to
59 deg, but only in slivers; the largest tilted patches were 35-40 deg over 5-10 m^2) and sagged carriageway edges
(the worst patch was a service road off Mill Lane, 17 m^2 tilted to 21-24 deg). It also cut new cliffs and lowered
602 vertices on or past the world's edge, where the surround stands at the ungraded height. Most of the gain comes
from working on triangles and `_just_enough`. The 1:1 limit acts on only 11 triangles; it removes the last
12 m^2 of paving newly steeper than 1:1 and costs no hidden paving.
Rejected. Each option was measured on the eight regions from the same inputs, and the reviewer measured them again:
- #65's Done-when, "no carriageway vertex lower than it was", i.e. leaving every corner of a carriageway's
  triangle where it is: 5,616 m^2 of paving under the ground, 53 m^2 of it more than 1 m under;
- #65's Done-when, "no paving steeper than it was", applied to paths only: 962 m^2 under the ground. Leaving
  every corner of a path's triangle where it is: 980 m^2;
- the same limit on all paving, pavements beside a kerb included: 6,266 m^2 under the ground. A 1:3 limit on all
  paving: 2,141 m^2; 1:2: 997 m^2;
- a 1:2 limit on paths: 571 m^2 under the ground, to bring paving newly steeper than 1:2 from 150 to 75 m^2. The
  owner should judge this trade from the Unreal shot of town-centre 547024, 121239 (the path #65 names: 8 deg
  before D58, 33 deg under D58, 25 deg now);
- kerb heights read from the graded ground, iterated: the pavement beside a levelled kerb then lies flat, but
  1,066 m^2 of paving lies under the ground.
Consequences (eight regions at 1b8bfac, D58 -> D61; faces sampled densely, not at vertices):
- paving under the ground: 415 -> 484 m^2; more than 0.3 m under: 78 -> 85 m^2; more than 1 m under: 5.0 -> 5.3 m^2.
  - Most of the deepest is Snatts Road (1.76 m) and Castle Rise (1.39 m): untagged default pavements under banks
    more than 2 m high, which D58's 1 m limit leaves.
  - The deepest new spots lie on the world's edge, which is no longer graded: hempstead E 548750, 1.22 m;
    ringles-cross N 123000, 0.75 m;
- paving newly steeper than 1:3 / 1:2 / 1:1: 661 / 247 / 12.4 -> 488 / 150 / 0 m^2.
  - About 375 / 75 m^2 of that is pavement beside a kerb, as under D58 (396 / 81): the pavement follows the graded
    ground up from its kerb to D52's cap.
  - The rest is paths between 1:2 and 1:1;
- visible waves stay at town-centre 547513, 121791 (the High Street below Regency Terrace). They are mostly the
  ungraded 2 m ground:
  - the carriageway has 47 m^2 over 20 deg, up to 48 deg, before any grading (42 m^2 now). Roads lying on a bank
    are #19;
  - the steps and footway up to the terrace have 26 m^2 over 20 deg before grading, 36 m^2 under D58 and D61;
- tarmac newly steeper than 1:10 / 1:5 / 1:3: 51.6 / 58.7 / 24.9 -> 9.9 / 3.6 / 0 m^2.
  - No tarmac vertex is lower than D58 drew it.
  - Against D52, 887 are lower by more than 0.2 m, the most 0.61 m (Castle Rise). All of it is levelling.
  - Walk heights are within 0.05 m of D52's (0.30 m under D58);
- terrain newly steeper than 45 deg: 1,200 -> 886 m^2. Newly steeper than 60 deg: 0 -> 8 m^2, on Snatts Road's
  bank (546776-546780, 121654), whose cells were already 55-60 deg;
- lowered vertices: 28,437 -> 16,488; on or past the world's edge: 602 -> 0. All 12 seams still meet with |dz| = 0;
- `test_world.py::test_hardly_any_paving_lies_under_the_ground_drawn` bounds hidden paving on the built world:
  - under the ground, at most 0.2 % of the paving drawn (now 0.17 %) and 0.7 % in any one region (the most now is
    harlands, 0.47 %);
  - more than GRADE_MAX_M under, at most 0.003 % (now 0.002 %);
- UNVERIFIED in Unreal. Revisit if the owner sees a path or a kerb ramp that looks wrong: the limit is one constant.

## D62: A roof whose wings hide a higher wing is searched one wing further
2026-12-08. #61. When the wings chosen for a roof include one standing 0.3 m above a higher pitched wing over more
than 10 % of it (`wings._hides`: a lean-to or a flat roof run on under a hip, its walls rising past the hip's eaves;
judged on the wings as drawn, a pair of gables as its two gables, as roof_report's `hidden` judges them), each of the
beam's finalists is improved a wing at a time (`wings._improve`: swap one wing for another hypothesis, or add one,
while the beam's score falls). The cheapest improved set that, refined, hides nothing replaces the chosen one if it
costs less. Every other roof is fitted as before.
Why: the beam keeps a few sets per size and no near copies of one wing, so it can miss a set two wings from its own.
At new-town 424502977 a lean-to over the whole length won and ran up to 1 m above the hip's eaves, hiding the hip
from the street (the unreal lane's seam-north pair); the hip with the lean-to beside it was two wings away.
Rejected: the same search for every roof. It moved 74 more roofs, some for the worse (new-town 454072521 became a
flat box with bumps): elsewhere a cheaper set is as often a worse-looking roof as a better one.
Consequences (roof_report on eight regions against adc0b93):
- 3 of 5,983 roofs move, none worse by rms: new-town 424502977 0.433 -> 0.362 (the hip shows), harlands 442957853
  0.313 -> 0.162 and 714056767 0.412 -> 0.400 (its main wing turns 90 degrees: a cross gable over the whole 9.9 m
  becomes a 4 m gable along the length, as the LIDAR's cross-profile at that end supports; a small gain in rms);
- roofs hiding a higher wing 46 -> 43; ledged roofs unchanged (124); complex counts unchanged; defects 0 in harlands
  and new-town; fitting a hiding roof costs ~0.7 s more (~35 s per eight-region build);
- the other 43 hiding roofs stay as they are: the improvement found no cheaper set that hides nothing (for 25 of
  them it found no new set that reached the test). It does not try every one-swap set. Some of the 43 are a higher
  gable inside a lower hip's or gable's box (new-town 449581749, harlands 714056768), which `hidden` and `_hides`
  count too: the count overstates the lean-tos run on under hips;
- review (FAIL, then fixed): new-town 424502977's lean-to still runs 1.2 m into the hip's box, its high corner 1.4 m
  above the hip's eave, a step on the hip's end slope that `hidden` does not count (the lean-to's box does not hold
  the hip's); the LIDAR drops ~1 m there, so the step may be real. UNVERIFIED in Unreal.

## D63: A wall box measures the lower roof along its ridge lines, and must draw no ledge
2026-12-08. #55. Refines D50.
(1) The lower roof in front of a wall must be a wing deep (MIN_WING_M), measured along each of the wing's ridge
lines from the wall to the last point inside the footprint (read exactly, every 0.05 m), not from the strip's end: at
a notch or an inner corner the footprint stops sooner.
(2) A set of wings is not chosen if a wing from a wall inside the footprint (a wall box, `_Box.wall`) draws a ledge
(`wings._wall_ledge`; `wings.ledges` is D50's measure, moved there from roof_report). A ledge another wing draws does
not count against it: the set without the wall box would draw it too.
Why: D50's review found most accepted walls in nursery-lane with ridge lines leaving the footprint within 3 m on the
low side, and 1-3 more ledged roofs per region than without wall boxes. The depth rule alone leaves some: on
nursery-lane, harlands, new-town and ringles-cross 3 / 15 / 10 / 18 ledged roofs against 3 / 14 / 8 / 17 without wall
boxes. Rejected:
- refusing also a wall box that stops on a cut line within 3 m of the far edge (the `_sliver` test elsewhere): it
  moved 15 roofs that had no ledge, ringles-cross 461011490 from three wings (rms 0.466) to one roof (0.653);
- refusing any set with a wall box that draws any ledge (the first version): it refused sets for ledges other wings
  drew (ringles-cross 462613686 lost a hip and kept its ledge);
- a cost for ledges (D50: the rim is left unsampled on purpose).
The review (FAIL) of the first version also found its depth read on the 0.25 m grid and rounded up, letting in walls
2.6-3.0 m deep that D50 refused (253 wall detections on 65 town-centre buildings); the depth is now read exactly
and never rounded up (a wall 2.99 m deep reads 2.95 m and is refused).
Consequences (roof_report, eight regions, against D62's code):
- ledged roofs 124 -> 105. Each region's count, and its ledged roofs one by one, equal those without wall boxes:
  harlands 14, hempstead 8, new-town 8, nursery-lane 3, ridgewood 1, ringles-cross 17, town-centre 46, west-park 8;
- 37 roofs move (town-centre 15, harlands 7, new-town 6, ringles-cross 4, hempstead 3, nursery-lane 1, west-park 1),
  34 of them to their fit without wall boxes. 32 had a ledge; those mostly fit worse by rms, as the wall box fitted
  the higher roof up to the step (ringles-cross 874824086 0.25 -> 0.40, three ledges -> none; harlands 442957842
  0.16 -> 0.27). 13 of the 32 still have a ledge, each as without wall boxes (town-centre 618073229: 0.417 -> 0.528,
  its ledge 1.01 -> 2.01 m). The 5 with no ledge move by at most 0.032 m (hempstead 465473558 0.331 -> 0.363), each
  to its fit without wall boxes: a wall the depth rule now refuses. #55's "moves nothing else" holds but for these 5,
  accepted as invisible (the coordinator's call, 2026-12-08);
- `ledges` reads five rays along an end and counts it if three are open: a wing end open on two rays only (part of
  its width; town-centre 456843007 in the first version) is not a ledge by this measure: two wall-box wings so open
  remain on the four regions scanned (The Highlands' front gable, 2.7 m, likely its real single-storey front;
  new-town 449581757's hip, 0.88 m), both as before;
- roofs hiding a higher wing 43 -> 45 (ringles-cross 874824086 and town-centre 532556909, as without wall boxes);
- The Highlands keeps its two front gables (rms 0.457).

## D64: An offset outline's roof is sampled where its building stands
2026-12-08. #52. An outline the check leaves offset with its street (verdict `offset`, D49/D50) keeps OSM's place,
but its roof is sampled from the LIDAR within LOCAL_SHIFT_M (1 m) of the shift the check recorded
(`outlines.offset_shifts`, `roofs.fit_roof(..., shift=)`), not of the outline. So is each `ok` member of a group left
offset (D59): it stays `ok` but carries the group's shift, so the two halves of a semi are sampled alike. The mesh
stays on the outline (D10). roof_report samples them the same way (`SHIFTS`, `roof_rms(..., shift)`).
Why: such outlines stand up to 3 m off their buildings, so sampled within 1 m of the outline their roofs took in the
gardens (cover 0.92) and fit far worse than their D44 redraws had (ringles-cross 461011506: 0.46 against 0.17).
Rejected: waiting for the alignment (#43) to move these outlines onto the LIDAR; it is not built, and the roofs are
wrong meanwhile. Neighbours offset alike but not judged offset (alone or in a group) are still sampled within 1 m.
The review of the first version found the `ok` halves left behind: four semis with one half sampled 2-3 m from the
other (town-centre 558582434/5 drawn with ridges at right angles).
Consequences (roof_report, eight regions, against D63's code): 24 roofs move, the 19 owned offset outlines
(ringles-cross 13, town-centre 4, west-park 1, hempstead 1) and 5 `ok` halves beside them:
- the 19: roof cover 0.92 -> 0.99; rms mean 0.504 -> 0.365 (their D44 redraws: about 0.35); 10 better by > 0.1 m
  (ringles-cross 464337301 0.73 -> 0.20, 461011506 0.46 -> 0.17, west-park 454735518 0.46 -> 0.18); ledged roofs
  among them 3 -> 0. 5 worse, one by > 0.1 m: ringles-cross 461011502, 0.35 -> 0.56; at the shift its window takes
  in the house's 2.8 m rear part, which the old one (cover 0.84) left out as garden, so the two are not like for like;
- three of the four semis now match: town-centre 422968681 and 424198269 both gables, eaves 3.83 / 3.93 m, ridges
  9.79 / 9.99 m (lean-tos against a gable before; 422968681's rms 0.377 -> 0.407); 558582435 and 558582434 both
  gabled_x, ridges 8.25 / 8.32 m (rms 0.73 -> 0.52); ringles-cross 488826517/8 with 464337301. The fourth,
  town-centre 424326307/303, does not, and both fit worse (0.70 -> 0.74, 0.74 -> 0.77): they are tagged
  `roof:shape=gabled` with `roof:orientation=across`, which nothing reads, so the tagged gable is fitted along the
  long axis (#71);
- the manifest lists only offset outlines with their shifts; the `ok` halves sampled at one are in the `ok` count;
- roof colours from the 2009 photo are still read inside the outline, not at the shift;
- UNVERIFIED in Unreal: 24 roofs change shape (ringles-cross 464337301: a lean-to rising 2 -> 10 m becomes a pair of
  lean-tos meeting at a ridge, like its neighbour's).

## D65: A place of worship's tower may carry a spire: a steep hip on a tower at most 8 m wide
2026-12-08. #53. On a building tagged `building=church|chapel|cathedral` or `amenity=place_of_worship`, the wings fit
also offers a spire on every box at most `SPIRE_MAX_M` (8 m) wide and about square (sides within 1.3x): a hip
(a pyramid on a square box) allowed up to `SPIRE_RISE_M` (25 m) and 80 degrees, where every other wing stops at 8 m
and 60 degrees. It is drawn as a hipped wing (the tower's walls up to its eave, the spire above), chosen by least
squares like any other wing, and never slid along its ridge (it stays on its tower). Nothing else is offered it.
Why: Holy Cross (town-centre 420045085) has a tower and spire at its west end (LIDAR: the tower top 12-13 m, the peak
25.5 m); no wing shape fitted a spire, so it was drawn as a gable at the 60-degree limit, eave 12.1 m, ridge 18.4 m:
a wedge that read as a spike. Rejected: spires up to 10 m wide: Holy Cross then took a 9.5 m pyramid from 8.3 m, its
foot buried in the nave roof (a spire, not a tower and a spire); steeper or taller wings for every building: a house
never has one, and the limits keep the fit from chasing trees and chimneys. The 8 m is set on one building, Holy
Cross (its tower box 7.5 m): a redraw widening that box past 8 m would bring the spike back. A spire is offered on
any squarish box up to 8 m on such a building, not only a tower's; to the beam a spire and a hip on one box are near
copies (`_alike`), and no spire is the single roof `fit_roof` must beat (it cannot draw one).
Consequences:
- Holy Cross: the tower 7.2 x 7.5 m to 12.0 m, its spire to 21.4 m (the 1 m LIDAR blurs the point: 25.5 m measured),
  rms 0.415 -> 0.390, no ledges, nothing hidden;
- roof_report on new-town, town-centre and ringles-cross (the regions with a place of worship in OSM, 7 owned):
  no other roof changes; the Grange Evangelical Church's (town-centre 424580539) two gables come out in the other
  order, the same roof; fitting is no slower; the spire's mesh is closed, nothing drawn twice, no cracks;
- left: the base at 6.4 m (the roof samples' 10th percentile) still fills the east porch, which the LIDAR shows at
  2.6 m; it is under a wing wide (3 m), so no wing can draw it. UNVERIFIED in Unreal (the `holy-cross` view).

## D66: Each street is levelled across, kerb to kerb and to the back of its pavements, by at most 1 m; the open ground round it follows, never rising under a building, water or a deck
2026-12-08. #19 step (b), the coordinator's option (c). `streets.shape` shapes the ground before anything is drawn
on it:
- `levelled`: each corner of a terrain triangle that holds carriageway, or a pavement beside it (`pavements`), goes
  to the street's level there, by at most `LEVEL_MAX_M` (1 m) up or down. The level is the ground as it was at the
  nearest point of the street's centreline (`Streets.centrelines`: the drawn ways, off any deck), blended over the
  centrelines no more than `LEVEL_BLEND_M` (4 m) further than the nearest (`_street_level`, weights 1 down to 0), so
  it passes smoothly from one street to the next. The street is then level across and climbs as its centreline does:
  a cut on the high side, a fill on the low one;
- `graded` (D58, D61) on that, the pavements' kerbs reading the levelled ground; its 1 m counts from there;
- `banked`: the open ground round what levelling and grading moved follows them, `BANK_ROUNDS` (3) cells out, no
  mesh edge steeper than `BANK_SLOPE` (0.7) or than it was, as far as two neighbours pulling apart allow;
- no corner of a triangle that holds a building, water or a bridge's deck (`spared`) is raised, by levelling or the
  banks; no corner of a carriageway's or a pavement's triangle moves with the banks; nothing on or past the world's
  edge moves (D61);
- levelling and the banks leave no path steeper than `SHAPE_PATH_SLOPE` (1:2) or than it was (`_no_steeper`); D61's
  own grading keeps its 1:1 (`PATH_SLOPE_MAX`, the owner's call).
Why: a road's edge lay on the 2 m grid's bank wherever OSM draws it off the LIDAR's flat strip, or wider than it is:
7,420 m^2 of carriageway steeper than 15 deg, 92 % of it across the road. Levelling what a walker sees fixes most of
it, whatever the cause; snapping roads to the LIDAR (step (a)) comes later, only where a shot shows one beside its
real one.
Rejected (each measured on the eight regions from the same inputs, faces sampled densely; `tools/street_ground.py`):
- the carriageway alone: the low side's pavement fell away down the fill (paving newly steeper than 1:2: 751 m^2),
  and the high side's, its kerb now lower, lay under the bank (paving hidden: 1,255 m^2);
- the nearest centreline's level alone: it steps where the nearest changes (299 m^2 of carriageway newly over 15 deg,
  the steepest face 75 deg; blended 119 m^2, 48 deg, before buildings were spared);
- a 1.5 m limit: 660 m^2 over 15 deg instead of 1,086, but 6,454 m^2 of new terrain over 45 deg before any banks;
- bounding the grading by the ground as it was, so levelling and grading together cut at most 1 m: the high side's
  pavement now sits lower, and 2,440 m^2 of paving lay under the ground (0.87 %, over four times the test's bound);
- no banks: 4,382 m^2 of new terrain over 45 deg (164 over 60); banks before grading (which then cuts again): 2,098;
  banks that keep every path's corners still: 246, and a crease at the nursery-lane patch (#65's shot 12) of 41 deg;
- raising ground under buildings (the first version, review FAIL): the fill rose against house fronts within a cell
  of a pavement's back edge, along the walls of 166 buildings by more than 0.3 m (33 by more than 0.7 m), and three
  front doors went (new-town 547782/120440, harlands 547884/120505 and 547834/120472: no storey's room under the
  eaves). It also raised a stream beside Baxendale Way by 1 m (harlands 548214/119766) and the ground 0.21 m over a
  footbridge's end (town-centre 547436/121028);
- paths held to 1:1 in levelling and the banks: 371 m^2 of paths newly steeper than 1:2, against 98 at 1:2 (D61
  alone: 76), for 43 m^2 less paving under the ground; a walk got a hump (harlands `eastbourne-road-to-old-common-way`,
  points 68-73, then 1.06 m down over 5 m).
Consequences (eight regions at b5f391e's inputs, D61 as on main -> D66; "newly" against the ground as it was):
- carriageway steeper than 15 / 25 deg: 6,445 / 1,638 -> 1,265 / 275 m^2 (as it was: 7,420 / 2,248); newly over
  15 deg 0.4 -> 168 m^2; the steepest face 51 -> 50 deg; clusters of 10 m^2 or more 122 -> 32;
- the worst places (m^2 over 15 deg within 15 m; the steepest face): Belmont Road 547033/121237 103, 33 deg -> 5, 18;
  Eastbourne Road 548406/119532 100, 32 -> 45, 24 and 547968/119821 77, 38 -> 23, 25; Rocks Road 546636/121727
  124, 51 -> 86, 38; Bird in Eye Hill 548673/120973 84, 43 -> 48, 37; Baxendale Way 548221/119770 115, 38 -> 24, 39
  (its stream stops the fill); Snatts Road 546874/121751 61, 40 -> 13, 22;
- what stays steep: where levelling would move the ground more than 1 m (Rocks Road, Eastbourne Road, Bird in Eye
  Hill: step (a)'s places); where a house, water or a deck stops the fill, which can tilt a road's edge further and
  drop the pavement below the road in front of it: harlands 547890/120506 by a house front, a face 15 -> 44 deg, the
  pavement 0.19 -> 0.81 m below the road top; new-town 547778/120435 26 -> 39 deg; ridgewood 547292/119447 13 -> 36
  deg. Of what got worse, a triangle with a spared corner holds 99 of the 240 m^2 of carriageway over 15 deg and
  steeper than on main, 185 of the 214 m^2 of pavement newly over 1:2, 365 of the 435 m of kerb below the road, and 32
  of the 170 m^2 of new terrain over 45 deg. Holding such a triangle to 15 deg instead un-levelled more road than it
  saved. And where two streets meet on a slope; and
  where the ground along a centreline itself steps, which levelling keeps (Rocks Road by deck 103964563, 546728/121658
  7 -> 27 deg). Carriageway newly steeper than 10 deg: 3 -> 673 m^2;
- paving under the ground: 484 -> 290 m^2 (0.17 -> 0.10 %); more than 0.3 / 1 m under: 85 / 5.3 -> 90 / 4.0 m^2. The
  most in one region: harlands, 0.47 -> 0.30 %. Deeper at the world's edge, which is not shaped (hempstead
  548749.5/120979.1 1.15 -> 1.55 m; ringles-cross 547739/122999.9 0.72 -> 0.92 m);
- kerbs, every 0.5 m along the 98.7 km of carriageway edge with paving beside it (the pavement's top 0.5 m out less
  the road's 0.5 m in; 0.12 m on level ground): off by more than 0.1 m 8,690 -> 1,637 m; the pavement below the road
  1,447 -> 435 m (mostly in front of a house the fill stops at); more than 0.4 m over it 894 -> 170 m;
- paving newly steeper than 1:3 / 1:2 / 1:1: 488 / 150 / 0 -> 1,406 / 311 / 5 m^2:
  - paths 113 / 76 / 0 -> 830 / 98 / 0; over 30 / 35 / 40 deg 72 / 35 / 15 -> 82 / 52 / 16; more than 10 deg steeper
    than they were 114 -> 991 m^2. A path ramps to a street levelled beside it, mostly to under 1:2;
  - pavements beside a kerb 375 / 74 / 0 -> 576 / 214 / 5, where a house front stops the fill and the pavement falls
    to it;
- terrain newly steeper than 45 / 60 deg: 886 / 8 -> 170 / 2 m^2;
- vertices moved more than 0.05 m: 10,183 lowered -> 42,906 raised and 99,973 lowered; 971 go down more than 1.5 m, at
  most 2 m (1 m of levelling, then 1 m of grading behind a pavement still under a bank); none raised under a building,
  water or a deck;
- seams: all 12 meet with |dz| < 1e-13. No longer by construction: chained path rules (levelling's, grading's, the
  banks') reach about 54 m, past REACH_M (30 m), and each region's ground past its edge now differs from its
  neighbour's from 16 m in (nursery-lane, whose DTM reaches 8 m past its edge, from 6 m, by up to 0.89 m). Only one
  building reads them: nursery-lane's at 547685/120149 hangs into new-town, its walls' ground there up to 0.07 m over
  new-town's (it sinks 0.5 m, BUILDING_SINK_M). `test_terrain_meets_without_a_step_at_every_seam` checks every build;
- #65's new spots: the Mill Lane island (town-centre, shot 04): paving under the ground 3.5 -> 2.1 m^2, 0.20 -> 0.06 m
  deep; its west tip clear (0.44 -> 0.04 m^2); the rest lies between two roads on two levels, where D61 keeps the
  upper one's edge. The nursery-lane bank (within 12 m of 547548/119631, shot 12): steepest face 52 -> 43 deg, but the
  crease where the patch meets the bank sharpens, 28 -> 40 deg at 547539/119639, 4 triangles over 40 deg (an issue
  if the shot shows it);
- built (all eight regions rebuilt on 5956fe6 with D66): carriageway over 15 / 25 deg 1,273 / 278 m^2 of 429,769
  (0.30 / 0.065 %); every manifest count (front doors included) as main's build; the walk
  `eastbourne-road-to-old-common-way` (harlands) rises up to 0.62 m along a street the fill raised, then drops 0.89 m
  over 5 m where it turns onto a path at the ground as it was (main 0.27 m), its steepest 5 m 1.27 -> 1.44 m;
- `test_world.py::test_hardly_any_carriageway_is_steep` bounds steep carriageway on the built world;
- UNVERIFIED in Unreal. Revisit LEVEL_MAX_M, or do step (a) at a place, where a shot shows a road still tilted or a
  bank too high beside it.
Superseded in part by D85 (open ground is cut by up to 2.5 m; 1 m near buildings, water, decks and no-room lanes).

## D67: A tagged gable's ridge runs as `roof:orientation` says, unless the LIDAR plainly shows it the other way
2026-12-08. #71. A building tagged `roof:shape=gabled` (or a shape drawn as a gable) with `roof:orientation=across` is
drawn `gabled_x`, its ridge across the long axis (`roofs.tagged_shape`); `along`, or no orientation, stays `gabled`.
A hip keeps its ridge along (this module draws no other). The LIDAR overrides the orientation, never the shape: where
the other gable fits with less than `ORIENTATION_GAIN` (0.85) of the tagged one's rms, the ridge turns. A house the
LIDAR does not see (`default_roof`) follows the tag, its rise over the half-span the slopes run (the half-length for
`gabled_x`).
Why: nothing read the tag, so the 72 gables tagged across were fitted along: town-centre 424326303, half of the
offset semi #52 left (Oaklea Way 15/17), was a gable of no rise beside its partner's. The LIDAR sees which way a ridge
runs far better than whether a roof is hipped or gabled, and some tags are wrong: Lion Mews 1, 4 and 7 (new-town),
tagged across with the rest of their terrace, fit along (rms 0.11-0.22 against 0.24-0.30; across, a 0.9 m roof at
8.6 m); Bolton Close's square units 1-3 (west-park), tagged along, fit across (0.05-0.07 against 0.20). Rejected: the
tag alone (it drew those six as near-flat boxes or no-rise gables); the fit alone (it ignores the mapper where the
LIDAR cannot tell, e.g. west-park's low-pitched commercial units). Over the 115 tagged gables the ratios lie at
0.27-0.76 (turned) and 0.966 or more (tag kept): 0.85 sits in that gap, and any value from 0.76 to 0.96 turns the same
roofs.
Consequences (roof_report on eight regions, against 5956fe6):
- 124 buildings carry `roof:orientation` (72 gabled across, 44 gabled along, 8 hips or half-hips), in town-centre,
  new-town and west-park. 73 roofs move, all of them tagged: town-centre 14 (Oaklea Way, Belmont Road), new-town 23
  (Harcourt Road, Vernon Road, Lion Mews 2, 3, 5, 6), west-park 36 (Saunders Close, Brambleside, Horsted Square,
  Bell Lane; Bolton Close's units 1-3 and one more along-tagged unit turned by the LIDAR);
- their rms mean 0.601 -> 0.337; 64 better by > 0.1 m; 5 worse, by 0.001-0.014 (west-park commercial units the
  LIDAR cannot tell apart, where the tag now decides); ledges, hidden wings and complex counts unchanged everywhere;
- Oaklea Way 15/17 (424326303/307) are both `gabled_x`; rms 0.770 -> 0.492, 0.738 -> 0.453. So #52's fourth semi
  matches. But their ridges (6.30 / 6.12 m) stand 0.5-0.7 m above the LIDAR's (5.58 / 5.66 m): the fitted eaves of
  these steep roofs, 1.6-1.7 m, are raised to the 2 m floor with the rise kept (#72; 5 of the 73 roofs);
- Lion Mews now alternates (1, 4, 7 along; 2, 3, 5, 6 across), as the LIDAR shows: 4 right-angle junctions, steps
  across those party walls of 1.0-1.3 m (median), the LIDAR's 0.7-1.1 m. Over the 58 changed touching pairs the
  drawn wall step's error against the LIDAR's falls 0.273 -> 0.202 m; one is worse (Belmont Road 3|4, 0.22 -> 0.72 m:
  3 a plain gable beside free-ridge neighbours);
- the review (PASS-WITH-UNVERIFIED) found the #72 lift and asked for a real-data test
  (`test_tagged_gables_on_real_roofs`);
- UNVERIFIED in Unreal: those 73 ridges turn 90 degrees.

## D68: 52 New Town's lean-to keeps its end inside the hip's box: the step there is the building's
2026-12-08. #70. New-town 424502977's lean-to runs 1.2 m into the box of the hip beside it and stands up to 1.4 m above
the hip's end slope there (D62's fit, left as it is). No rule ends a lean-to at a higher wing's eave line.
roof_report gains `steps`: the tallest face any wing's end draws on a higher wing's roof (an end 0.3 m or more inside
that wing's box, inside the outline).
Why: the LIDAR puts the step where it is drawn. Along the outline's high side (b = -4.6) it drops from the lean-to's
6.5 m to the hip's 5.1 m at a = 0.4-0.9, at the lean-to's end (0.61), not at the hip's eave line (-0.61), where it is
still 6.7 m; at b = -2.6 it runs on at 6.6-7.0 m from a = -1.1 to 0.4. Ending the lean-to at the hip's eave line
(the first version of this decision) tripled the error in that 1.2 m strip (squared error 1.37 -> 4.19 over its 34
samples; 0.4 m under the LIDAR on its high half), hidden in the roof's rms (0.362 -> 0.372); its review FAILed it.
Rejected:
- ending a lean-to's end on a higher wing's eave line after the search, where that adds at most 10 % to the error:
  it moved 52 New Town against its LIDAR, and with its slips fixed (the first box skipped, widths of 2.99995 m read
  as narrower than a 3 m wing) would have moved 3 more town-centre roofs;
- ending every wing whose end stands on a higher roof, inside the search: 104 roofs moved, 29 worse by > 0.05 m rms,
  16 lost their wings, faces fell only 227 -> 150. A gable or flat roof stopped part-way up another roof is as often
  what the LIDAR shows (a cross wing, a dormer, a flat-roofed block against a pitched one).
Consequences: no roof changes. `steps` counted 227 roofs with a face over 0.3 m in the eight regions (34 of them a
lean-to's; read from ends 0.28 m inside, before the review's fix to 0.3 m): a measure for later work, not a defect
count.

## D69: A house touching one another region draws is matched with it there and here, from the same inputs
2026-12-08. #69. Each region also fits and reads (LIDAR roof, 2009 photo, shop points) the houses another region
draws (D21) that touch one of its own, directly or through a row of such houses (`meshes.seam_neighbours`), as far
as `build.SEAM_REACH_M` (40 m) past its edge and inside its own LIDAR, and chooses roof materials (D60) over its
own houses and those together. It draws only its own; the others' choices are used for
nothing else. The manifest lists each pair across a seam (`roof_seam_pairs`: this house, that one, both materials as
chosen here, one roof or not) and counts `roof_pairs.across_seam_mismatched` (0 by construction: one region's own
view); `test_world.py` pairs every region's list with the drawing region's, corners too, and checks both see the
same pairs and choose the same, that a pair sharing a roof is drawn in one material, and that the lists hold most of
`across_seam` (counted apart from them).
Why: a semi split by a seam was grouped by neither region, so each half chose alone. The two regions compute alike
because the inputs are shared: ownership on raw OSM (D21), the world's one shift field (D22), every building's
outline check (D44), and LIDAR and OSM margins (64 and 50 m; nursery-lane's older LIDAR cache reaches 10 m, and its
seam houses lie within 9.5 m: a house beyond its LIDAR is left out, and the test would show a pair it splits). The
review checked it on all eight regions: the 53 houses another region draws were fitted, read and grouped exactly as
their own regions do. Rejected: one region owning the other's half for its material (the builds are
independent, so neither can read the other's output); a choice from tags and ids alone for such pairs (it would
ignore a half's photo reading, D35).
Known and left: the photo crops are JPEG re-encoded per region, so the same house's reading can differ between two
regions (up to 0.0038 in warmth, the clay line at 0.008): a reading within that of the line could choose apart, and
the world test would say so. None of today's seam groups has a photo reading (all are D39 draws).
Consequences (all eight regions rebuilt):
- 13 groups cross a seam, 53 houses: 4 semis and 9 terraces (harlands|ridgewood 1, hempstead|town-centre 2,
  hempstead|ringles-cross 4, nursery-lane|ridgewood 2, ringles-cross|town-centre 4); each pair listed from both
  sides, all one roof, all one material. Choosing alone, 7 of them had two (as the #63 review found); the 2
  nursery-lane houses touching houses outside the world (Sand Ridge) are matched with them too;
- 18 houses the regions draw change material: clay in hempstead 246 -> 239, ringles-cross 401 -> 407, nursery-lane
  141 -> 139, ridgewood 103 -> 104; two town-centre houses swap. `across_seam` stays 28; no roof shape changes;
- each build fits the neighbours' 55 roofs too (in all), seconds;
- the first version collided with the town lane's D66 on a variable name after the rebase (`near`) and crashed every
  build: the review caught it before the push;
- UNVERIFIED in Unreal: seam rows that were part clay, part slate now draw one material.
Superseded in part by the new-barn-lane join (cab9b80, bfc138a): the Sand Ridge houses that nursery-lane's two
touch are no longer outside the world. new-barn-lane draws them, and the semis are matched from both sides (clay).

## D70: A fourth lane, `textures`, replaces the procedural textures with photographic CC0 ones
2026-12-08. The owner asked to improve textures across the board and chose photographic textures. A fourth lane,
`textures` (`c:\source\vuckfield-textures`, branch `lane/textures`), owns:
- `pipeline/vuckfield/textures.py` and the texture sets themselves;
- which surface gets which texture: wall materials by building kind and age, ground, roads, paving, roof coverings;
- the PBR maps written into the glb materials (base colour, normal, roughness), UV scale.
The buildings lane keeps building geometry (roof shapes, outlines, window and door placement). The unreal lane
keeps `unreal/`. A material change there (a master material, macro variation) is asked of the unreal lane through
the coordinator.
- **Sources:** CC0 photographic texture libraries (ambientCG, Poly Haven), each set listed in
  `world-builder/memory/sources.md`. They are downloaded into `data/cache/textures/` (shared, untrusted, read with
  `python -I`), never committed. A build without them must still work in CI: either the CI seed carries them
  (`pipeline/tools/publish_source_data.py`) or the procedural texture stays as the fallback.
- **Unreal:** only one Unreal run at a time. The textures lane may run short `experiment.ps1` previews (under 10 min)
  after the coordinator says the editor is free; the unreal lane's checks come first. Texture changes reach every
  region, so the lane pushes in batches (walls, roofs, ground, roads), one Unreal check each.
Why: the textures were 256 px procedural tiles, one per material, with no normal maps and no local variety (no
tile-hanging, weatherboarding or flint). That is now the largest gap between the screenshots and Uckfield, and it
barely overlaps the geometry work in the other lanes. Rejected: improving the procedural textures (it keeps "no
licence questions, no binary assets", but cannot reach photographic detail); giving it to the unreal lane between
checks (its checks fill most hours, and the work is mostly pipeline-side); waiting (nothing it depends on is moving).
Consequences: more Unreal checks queue, and import and check times grow with texture size; measure both. Bigger
glbs and longer imports are a cost to keep in view (1K-2K maps, not 4K, unless a shot shows the need).

## D71: Blender 4.5 LTS is a local preview tool: `render_glb.py` frames as Unreal does; not the pipeline, not CI, not a gate
2026-12-08. The owner approved it. `pipeline/tools/render_glb.py` (the lane's venv) starts Blender 4.5 LTS headless
(`blender -b`); Blender's own Python runs `render_glb_blender.py` (bpy only, never the vuckfield package). It renders
built regions, or the world with its surround, where Unreal puts them: each region at its BNG offset from world.json's
origin, Blender's y north being Unreal's y south mirrored; trees as Unreal's instances. Cameras come from manifest
viewpoints, BNG `--from/--look` (heights over the drawn ground, or `120aod`), `--camera` or an `experiment.ps1`
spec.json, at 90 degrees across and 1920 x 1080 (Unreal's level viewport and shots). Lighting is Unreal's sun (pitch
-35, yaw -140) and a sky, rendered with EEVEE. Every lane previews a visual change with it before pushing (CLAUDE.md).
The Unreal check stays the gate: a preview passes nothing.
Why:
- The only visual check was Unreal: 20-40 min a check, one at a time, every lane queued behind it. The numpy z-buffer
  (`render_view.py`) shows shape only.
- Measured on the f13abb8 build against Unreal's f13abb8 shots, the same cameras, 73 views (nursery-lane 5,
  town-centre 11, the world's 24, the unreal lane's `after-71-69-f13abb8` spec 32, one `--from/--look`):
  - framing: every view lines up with Unreal's at 0 px (phase correlation of edges, 2 px steps);
  - colour: 13.9 of 255 per channel (median abs difference on 96 x 54 thumbnails), Blender about 9 levels darker;
  - time, shader cache warm: nursery-lane's 5 views in 6 s, town-centre's 11 in 15 s, the world's 24 in 72 s
    (load 9 s, then about 2.5 s a view); `--fast` (960 x 540) 2 views in 3 s; Cycles (OptiX, 64 samples, denoised)
    9 s a view;
  - determinism: the same job renders the same PNG, to the pixel (EEVEE, this GPU and driver).
Rejected:
- Blender as a gate, or in CI. Its lighting is not Unreal's (no Lumen, no SkyAtmosphere haze, no M_Foliage), so its
  verdict would differ from what the owner plays. CI's ubuntu runners have no GPU and no Blender.
- bpy inside the pipeline: a second geometry path beside trimesh, untestable in CI. The pipeline makes glbs; Blender
  only reads them.
- Textures, PBR, shadows and cut-out leaves in the numpy z-buffer: a renderer rewritten by hand. It stays for shape
  checks where Blender is not installed.
- Unreal for previews (a second editor, `-game`, Movie Render Queue): one Unreal at a time on this PC, minutes to
  start and import; it is the queue a preview must avoid.
- Cycles as the default: 9 s a view against about 1-2 s. EEVEE runs headless here (OpenGL, RTX 4070 Ti SUPER);
  `--engine cycles` stays.
- The Nishita physical sky: its scale needs exposure per view. A gradient read off Unreal's shots is fixed and
  renders alike in EEVEE and Cycles.
Consequences:
- Where the look differs (`previews/vs-unreal-f13abb8/` in `c:\source\vuckfield`):
  - tree crowns are darker and crisper, and cast leaf-sharp shadows where Unreal's are soft;
  - distant trees in aerials keep their dark green: there is no atmosphere haze;
  - shaded walls take a pink bounce from the red landmark highlights (screen-space GI) where Unreal's are blue-grey;
  - asphalt is a little bluer; the sky is greyer at the horizon and its edge softer.
  Judge shape, placement, materials and shadows' direction by it; judge light and colour in Unreal.
- Blender 4.5.10 LTS at its default path, or VUCKFIELD_BLENDER. The tests that render skip without it (CI) and while
  an Unreal editor runs.
- `render_glb.py` refuses while an Unreal editor runs (one GPU; a check's walks could suffer). `--while-unreal`
  overrides it, with the unreal lane's say. Whether a preview really slows a check is unmeasured.
- Output goes in `previews/` (git-ignored). `render.json` gives each view's `-Camera` string, so experiment.ps1 can
  shoot the same view, and each material's maps. The textures lane's normal and metallic-roughness maps load through
  Blender's glTF importer (a test checks they are wired).
- The look (`ENVIRONMENT`, `LOOK`) is calibrated on four f13abb8 shots. Calibrate again when `_spawn_environment`
  changes: render with the tool itself, then compare thumbnails.
- The first run on a PC compiles EEVEE's shaders (35 s for a test scene); the driver keeps them after that.

## D72: An eave fitted under the 2 m floor is raised to it and the roof refitted there, so its ridge stays near the LIDAR's
2026-12-08. #72. `roofs.fit_roof` floors a pitched roof's eave at `EAVE_RANGE_M[0]` (2 m). A fitted eave under the
floor is now raised to it, and wherever eave and rise come from a least-squares fit (a tag's shape over a flat
house's included) the rise is refitted with the eave held there, trimmed as the fit is (`roofs._trimmed_rise`).
Before, the fitted rise was kept, so the whole roof, ridge included, was lifted by as much as the eave. A roof from
percentiles (the flat-house fallback) keeps its ridge; a free ridge's eaves are never under 2.5 m.
Why: #71's review found Oaklea Way's chalet bungalows (town-centre 9-17) fitting eaves of 1.56-1.71 m. They were drawn
with ridges of 6.12-6.33 m against LIDAR maxima of 5.58-5.70 m (6.40 at no. 9). Rejected:
- keeping the fitted ridge and shrinking the rise (#72's first suggestion): exact on a sharp synthetic roof, but on
  the 1 m LIDAR it stands 0.14-0.31 m over the highest sample, against the refit's 0.04-0.14 m (the row's unfloored
  houses, 10-28: -0.03 to +0.16), and fits worse (no. 15: rms 0.321 against 0.292);
- a lower floor: walls under 2 m.
Known:
- on a sharp synthetic roof the refit draws the ridge 0.16-0.30 m under the true one, as the shallower slopes share
  the floor's error. The 1 m LIDAR's blurred ridges do not show it (above);
- lean-tos' ridges come down less: town-centre 424580543 still stands 1.70 m over its highest sample, 435857501 1.32
  m, hempstead 1560581598 0.69 m (0.06-0.19 m lower than before);
- the refit rise may fall under MIN_PITCHED_RISE_M; the shape is kept, shallower (town-centre 548588542: rise 0.41 m,
  rms 0.424 -> 0.207).
Consequences (roof_report, nine regions, on 97465c3's inputs, before the new-barn-lane join):
- 20 roofs move, all better (mean -0.122 m rms, the least -0.001): town-centre 14, ringles-cross 2, and one each in
  hempstead, new-barn-lane, new-town and ridgewood. They are 8 lean-tos, 6 gables across, 4 gables along and 2 hips;
  the most moved is ringles-cross 492629178 (0.724 -> 0.331). No shape, ledge or step changes; no complex roof moves;
- Oaklea Way 9-17: ridges 5.70-5.79 m, rms 0.45-0.52 -> 0.29-0.39. The drawn ridges of 15-25 now spread over 0.43 m
  (1.01 before), against the LIDAR ridge bands' 0.26 m; 9-17's ridges stand 0.31-0.36 m over their bands' medians
  (#72's "about 0.3 m");
- tests `test_a_floored_eave_keeps_the_ridge` (synthetic, three shapes) and `..._on_real_roofs` (Oaklea Way);
- UNVERIFIED in Unreal.

## D73: A strip ending where the outline turns, less than a wing short of its side, is offered as a gable run on to it
2026-12-08. #74. Refines D50 and D63. `wings._boxes` refuses a strip that leaves under a wing's width (3 m) to the
footprint's side (`_sliver`: an outline drawn too big). Where that end is a corner where the outline turns by
`TURN_MIN_DEG` (30 degrees) or more (`wings._turning`), the strip is now offered after all, as one shape: a gable
across it whose slope runs on, at its own pitch, to the footprint's side. This is a catslide (`_runon_boxes`; shape
`runon`, drawn as two lean-tos meeting at its ridge). Its foot may stand under the 2 m eave floor (D72), down to
`RUNON_LOW_M` (1 m): it is the slope's own line, extended past the sampled interior as every eave is, and a floor
there would refit the slope off the LIDAR's (the garages: the LIDAR reads 1.1-2.0 m a metre inside the west wall,
and lower in the rim the fit leaves out as blur, 0.65-1.85 m; their west wall is drawn at 1.21 m). Like D48's wall
boxes, run-on gables are extra options, searched with the old hypotheses alone; the rest of the search, the hide
fix-up's (#61) included, runs as before over the old ones. A set with one replaces the old choice only if:
- it costs less;
- it fits the LIDAR with at most `RUNON_GAIN` (0.9) of the old set's squared error;
- it hides no higher wing (#61);
- it draws no ledge (D63's veto, `_wall_ledge`).
Where no set of wings was accepted before, it must only beat the single roof (`ACCEPT`), as any set must.
Why: each of D63's two worse roofs needed a box the sliver rule refused:
- the garages' N-S gable (ringles-cross 874824086, a -3.38..1.79), beside the north block's 2.56 m west strip;
- 7 Harlands Mews' main roof (harlands 442957842, b -4.73..2.32), beside its wing's 2.41 m.
Rejected:
- offering such strips as every shape, refused if they draw a ledge: the garages' gable then left the flat base
  showing beside it (vetoed), and 7 Harlands Mews took a pair of cross gables, one of them a phantom on the main
  roof's north slope, 1.3 m over the LIDAR;
- run-ons chosen on cost alone, as the wall boxes are: 9 Harlands Mews (0.162 -> 0.262) won on fewer wings, fitting
  worse;
- run-ons that fit better by any amount: four moved for 0.000-0.014 m, one of them (132 High Street) gaining a 0.94 m
  step;
- a run-on at any vertex on the strip's end line (the first version; its review FAILed it): 948 strips ended only at
  party-wall points or bends under 30 degrees, and 4 of the 13 then chosen came from them (41/43 Barnett Way drew
  two run-ons over almost one box, a valley along the LIDAR's single ridge). Two of the four fitted better and are
  given up with it: 48 Uplands Close (0.299 -> 0.232, its ridge really off the middle) and 59 The Drive (0.226 ->
  0.187);
- charging a penalty to every wing, the base dropped or not (#77): it gives the garages' east arm its own gable, but
  it is a separate question, since across the town it moves 113 roofs, 43 of them worse.
Consequences (roof_report, nine regions, on 97465c3's inputs, before the new-barn-lane join; of the code as pushed):
- 9 roofs move, all better (mean -0.067 m rms, the least -0.023): town-centre 4, and one each in harlands,
  nursery-lane, ridgewood, ringles-cross and west-park; 2 single roofs become wings. The garages go from 0.396 to
  0.301, their N-S arm gabled and its west slope run on; 7 Harlands Mews from 0.269 to 0.226, its wing a cross gable,
  not flat-topped; west-park 424326289 from 0.229 to 0.108;
- ledged roofs 105 -> 104 (west-park 424326289 loses one); hiding a higher wing 44 -> 43 (the garages); steps over
  0.3 m 231 -> 231 (the garages gain a 0.69 m face, nursery-lane 545931907 loses its 2.92 m one). The 9 roofs draw
  nothing twice and no cracks (`defects`);
- left, on #74's two roofs: the garages' east arm is still a gable whose box spans the plan's empty corner, rising to
  4.0 m at its inner wall where the LIDAR has 2.3-2.5 m (it wins on the wing a dropped base frees: #77); 7 Harlands
  Mews keeps a 2.05 m face, now on its cross gable's west side: the fit prefers that gable over a 1.75..6.25 (total
  17.4) to one over the whole wing (a 0.73..6.25, 20.4), and west of it the run-on slope stands 0.8-1.0 m under the
  LIDAR;
- left: Hempstead Road 470803646 (town-centre, single gable before) takes a run-on and a pair of cross gables. The
  east one is real; the west one is a phantom on the south slope, up to 2.2 m over the LIDAR (the gable was 1.2 m
  over there). rms 0.355 -> 0.296;
- tests: `test_a_gable_whose_slope_runs_on_where_the_building_turns` (synthetic, three rotations: rms against the
  truth 0.026/0.016/0.000, against 0.232/0.126/0.106 before), `test_roofs_at_a_turn_follow_their_lidar`,
  `test_an_outline_turns_at_its_corners_not_along_a_wall`, `test_no_run_on_where_the_outline_does_not_turn_on_real_data`
  (41/43 Barnett Way), and the batched heights against each box's own;
- UNVERIFIED in Unreal.

## D74: The ground may rise against a building's wall, by at most 0.5 m, never under it; a front door's sill stands on the highest ground across the door
2026-12-08. #73, the owner's call on #19's pairs: raise the ground against a house front (rather than let the
pavement fall to it). Refines D66, whose levelling and banks spared every corner of a terrain triangle that holds a
building:
- `streets.under`: only the vertices inside a footprint may not rise (with, as before, the corners of triangles that
  hold water or a bridge's deck, `spared`);
- the other corners of triangles that hold a building (`walls`, build.py) may rise, by levelling and by the banks,
  by at most `streets.WALL_RISE_M` (0.5 m) over the ground as it was;
- a house's ground floor, and its front door's sill, is at the highest ground across the door as the wall draws it
  (`meshes.door_ground` reads the drawn door's foot, then the building is drawn again on that floor), not at the
  door's point; unless that leaves no storey under the eaves for the door, which then stays on the floor at its
  point. A shop has no door: its floor stays at the ground at its front point.
Why: a house front within a cell of a pavement held that cell's corners, so the levelled pavement fell to the house:
harlands 547890/120506's pavement lay 0.81 m under the road; 3,329 m^2 of pavement lay more than 0.1 m under its
street's level. And a door's floor at its point left the ground along the rest of the door over the sill: 1,286 of
the 6,091 doors by more than 5 cm, up to 0.945 m (measured on the built door meshes, on the ground each region
draws, its neighbours' past its edge).
Rejected (each measured on all nine regions from the same captured inputs, main's code against each variant;
`wip-town-scripts` on `wip/town-73`, exp73c):
- no cap (rise up to LEVEL_MAX_M, 1 m): new-town w454072647 (Garden Cottage, Selby Gardens) lost its front door, its
  floor raised 0.95 m to within half a storey of the eaves; the ground along 37 buildings' walls rose more than
  0.6 m. In new-town that door stays up to a 0.9 m cap;
- caps of 0.6, 0.4, 0.3 m: every door stays at each; pavement more than 0.1 m under its street's level 1,313 / 1,506
  / 1,644 m^2 (0.5 m: 1,381; no cap: 1,156); kerb with the pavement below the road 207 / 250 / 269 m (0.5 m: 228).
  0.5 m keeps 90 % of the pavements' gain and 79 % of the kerbs' with a margin on every door;
- the door's floor at its point (main): buries sills, as above;
- the door's span worked out apart from the wall's drawing (the first version, review FAIL): on a wall of an even
  number of bays the door's point lies on a bay boundary, which the two settled differently, and split walls draw
  the door on a piece; for 353 of harlands' 914 doors it read another bay, and about 296 sills stayed buried by more
  than 5 cm (new-town w622841044 about 1.3 m; read on each region's own ground past its edge). A measure computed by
  the rule itself had shown 0;
- the same floor for a shop (no door): town-centre w454490368's shopfront rose 0.9 m onto a bank.
Consequences (nine regions, from inputs captured on main at bfc138a, whose pipeline is f22f5d9's; main -> D74;
"newly" against the ground as it was):
- pavement beside a kerb more than 0.1 / 0.3 / 0.6 m under its street's level: 3,329 / 865 / 298 -> 1,381 / 469 /
  197 m^2; kerb with the pavement below the road 473 -> 228 m, off its 0.12 m by more than 0.1 m 1,703 -> 1,379 m;
- carriageway steeper than 15 / 25 deg 1,346 / 287 -> 1,234 / 236 m^2; paving newly steeper than 1:3 / 1:2
  1,450 / 317 -> 1,224 / 223 m^2; paths 837 / 101 -> 844 / 101; terrain newly over 45 deg 172 -> 160 m^2;
- nothing raised inside a footprint, or in a triangle holding water or a deck; the ground along 136 buildings'
  walls rises more than 0.3 m, none more than 0.5 m;
- front doors 6,091 -> 6,091, none moved; on the built door meshes, sills buried more than 5 cm 1,286 -> 0, more
  than 1 cm 3,609 -> 10 (at most 0.03 m: the foot is read at 9 points and the ground can peak between them at a
  terrain triangle's edge). The price: where the ground falls steeply across a door, its sill now stands over the
  low side: more than 0.3 m over the ground at the door's middle 11 -> 28 doors, more than 0.5 m 1 -> 4; over the
  lowest ground across it more than 0.3 m 66 -> 154, more than 0.5 m 13 -> 31, up to 1.12 m (hempstead
  547903/120761). They were buried at the high side instead; no door was kept low (its floor raised would have left
  no storey for it) in this build;
- the three spots (#73's), steepest carriageway face within 10 m and the lowest kerb step: harlands 547890/120506
  44 -> 31 deg, -0.81 -> -0.46 m; new-town 547778/120435 39 -> 24 deg, -0.53 -> -0.25 m; ridgewood 547292/119447
  36 -> 20 deg, -0.50 -> -0.19 m. The pavement's deepest point under its street's level: 1.37 -> 1.12 m (its back
  edge -1.38 -> -0.96), 1.28 -> 0.88, 0.98 -> 0.59. There the
  houses stand 0.9-1.6 m under the street's level, and the pavement still slopes down to them over its last metre;
  levelling it fully needs more than LEVEL_MAX_M or a retaining edge (a later step, if a shot shows it).
Revisit if a shot shows a door standing visibly over its ground (a step mesh, or the floor capped over the door's
point), or the pavements at the three spots still read wrong.

## D75: The railway shapes its own ground: down to the track's by a platform, up to the rails at a level crossing
2026-12-08. #64 and #51, the owner's calls (level the ground under the station track; raise Hempstead Lane to the
rails). Refines D56, which rejected grading the terrain under the bed. `rail.shape_ground`, in build.py right after
`streets.shape`, on the shaped heights; nothing in `no_rise` moves (under a building, in a triangle holding water or
a road's deck):
- **By a platform (#64).** The ground under it and between it and its track (`platform_outline`, unclipped, and the
  band between them) within `LEVEL_HALF_M` plus `PLATFORM_CELLS` (2) cell diagonals of the track's centre, where the
  track's level reads it, goes down to the track's own ground where it was higher: the DTM along the centreline,
  median over `TRACK_SMOOTH_M`, read off the line's decks (under a deck it is the river's bed) and interpolated
  across them. Paving near the platform keeps its ground (`paving`: any highway within 20 m, so a footway reaching
  its end), and so does a vertex whose triangles also hold open ground past the platform's back edge or ends.
- **At a level crossing (#51).** Every corner of the terrain triangles that hold the road within `LEVEL_HALF_M` of
  the track's centre goes up to the highest road across that width at its chainage, so the road under both rails
  is at least that level between the grid's vertices too; past them the ground rises by the raise at their nearest
  point, running out over `CROSSING_TAPER_M` (6 m). Never down: a corner on the high side keeps its ground, so the
  rails may still twist, by less than `MAX_TWIST_M`.
- `TrackLevel` sinks a rail fully at chainages within `CHAIN_STEP_M` of a crossing's road, so a rail on the road's
  edge lies between two that do (it stood up to 5 mm more proud there); `RAIL_FLUSH_M` 1 cm -> 8 mm, so heads whose
  vertices are 0.5 m apart stay within 1 cm of a road that bends between them (sampled densely: up to 1.13 cm).
Why: the 2 m grid smeared Uckfield's platform edge into the track, and the track's level (the highest ground across
it, D56) rode a 0.5 m hump at E 547504 and another at E 547424, the platform's top with it (#64, #35); Hempstead
Lane fell 7 cm across the track, so its lower rail stood 3-5 cm proud with the twist capped (D56).
Rejected (prototypes on main's captured inputs: x51proto.py, proto3.py, p64b.py in the town lane's scratch):
- the track's ground from the DTM including under the decks (session 8's prototype): next to the Uck bridges the
  median took the river's bed;
- every vertex inside the platform's outline lowered (the first version, review FAIL): the platform is 3.5 m wide,
  so its back edge's vertices went down too and their triangles pulled the open ground behind it into a ditch, up
  to 0.94 m deep at E 547303 (by the station building's west wall, 22 m in front of the `station` viewpoint) and
  0.84 m at E 547502: 110 m^2 of open ground lowered, 15 m^2 by more than 0.15 m;
- a longer median for the track's own ground (10, 15 m): E 547302's rise and fall 0.071 -> 0.069 / 0.067 m;
- sparing a margin round the decks: 3 m kept the E 547424 hump at 0.24 m, 5 m at 0.20 m; with none, no deck's end
  or height moved;
- at the crossing, only the vertices within 1.2 m of the centre level, tapering outside (the lane's first plan): on
  the 2 m grid a rail then lies in triangles with tapered corners, and the rails twisted 3.9 cm on a
  5 % cross-slope, the lower one up to 1.5 cm proud at the road's edge;
- every corner set exactly to the level (down too): flush with no twist, but it cuts the lane's high side;
- tapers of 4 and 8 m: the lane's steepest grade over 1 m 0.190 / 0.169, its sharpest change of grade 0.175 /
  0.155 per m (6 m: 0.176 / 0.161; as built 0.168 / 0.088).
Consequences (hempstead and town-centre rebuilt on 01a4fd5's code; no other region's glbs changed; measured on the
built meshes against 01a4fd5's build):
- Hempstead Lane: rail heads over the road under them, left (the low side) +0.029..+0.054 -> +0.007..+0.009 m,
  right +0.008..+0.012 -> +0.006..+0.009; 35 vertices raised, up to 0.33 m. The lane rises to a strip level over the
  track and falls 17 % from its edge: steepest grade over 1 m 0.171 -> 0.176, sharpest change of grade 0.088 ->
  0.161 per m, at one grid line (a crest, not a step: no height change over 0.1 m larger than before). Judge it in
  Unreal (#51's pair);
- the station: 64 vertices lowered, up to 0.97 m (under the platform, where the grid held its top); no open ground
  behind the platform moves. The rails' worst rise-and-fall over any 10 m by the platform (from the chord): 0.239 m
  at E 547504 -> 0.075 at E 547302. Places over 0.05 m: seven (also E 547423 0.164, 547514, 547494, 547438) -> two:
  E 547334, the east end of the bridge deck w403865117 (River Uck), 0.072 as before; and E 547302, on w3590857 west
  of that bridge, 0.044 -> 0.075: the centreline DTM's own dip (19.876 at E 547297, 19.807 at E 547301, 19.898 at
  E 547307), which the smear had masked, deepened where the buffer-stop end, held by open ground, keeps the higher
  ground across the track. #64's done-when (0.05 m) is not met there; #64 stays open. Untried: lowering to the
  DTM's highest ground across the track, smoothed as TrackLevel does, not its centreline (0.045 there on the
  captured DTM);
- the east 4 m of the other bridge deck, w798097484 (River Uck), no longer climb onto the old hump: heads at E 547419 20.70 -> 20.59 m,
  the bed 20.50 -> 20.43; the decks themselves (ends, heights) as before;
- the platform's track edge over the nearest head 0.868-0.906 -> 0.885-0.896 m (UK 0.865-0.915); its top's median
  over the DSM by E (captured inputs): 547345-547430 +0.10 -> +0.04, 547430-547500 +0.22 -> +0.17, 547500-547548
  +0.46 -> +0.33 m (#35 asks for the last); both platform ramps as they were; trees there follow the ground;
- latent: the kerbs read the street's level from before `shape_ground`, so a crossing road with pavements would
  leave its kerbs low (Hempstead Lane has none).
UNVERIFIED in Unreal.

## D76: Photographic walls: pinned CC0 sets in the cache, resynthesised into bay-by-storey tiles with normal and ORM maps; Sussex walls by a draw
2026-12-08 (textures lane, #76). Batch 1 of D70.
- **Sets** (`pipeline/vuckfield/photos.py`, sources.md): ambientCG Bricks085 (red: its bricks pulled to a warm
  red-orange and its wide lime joints a little darker, apart, so the wall reads red from afar as Uckfield's stock
  brick does, not the photograph's greyed pink: coordinator's review), Bricks105 (buff), PaintedPlaster017
  (render, tinted white and cream), WoodSiding009 (weatherboarding, tinted white); Poly Haven roof_3 (tile-hanging).
  `tools/fetch_textures.py` (`python -I`) puts each in its own `data/cache/textures/<set>/`, keeping only its maps,
  each pinned by sha256. A build reads a set only as pinned (present but different: an error) and falls back to the
  procedural texture only when it is absent (CI; `VUCKFIELD_PHOTOS=0` forces it). The manifest's `textures` says
  which each wall material used.
- **CI: the fallback, not the seed.** CI builds procedural walls; `tests/test_textures.py` runs the photographic path
  on a synthetic set, so both are tested there. The seed (D19) stays OSM and EA data, not republished per batch.
- **Tiles.** Plain walls, facades and doors share one tile per kind, one bay by one storey (3.0 x 2.7 m) at 1024 px
  (~3 mm a pixel), so a door's brick meets the facade's as the procedural 36 x 14 did. Each is rebuilt course by
  course from the photograph: courses scaled to UK sizes (brick 75 mm; boards 150 mm; plain tiles 123 mm, 22 a storey,
  twice roof_3's period), each course cut between two perpend joints and kept in its place (cutting all at the edge
  lined the joints up into one vertical seam), the change of columns crossfaded across each bed joint; boards one
  strip each from the photograph with its vertical joint cut out, stretched over the bay (43 %: grain stretched
  along a board shows little, unlike a brick's length), a shadow under each lap (repeating its joint read as short
  planks: coordinator's review); render crossfaded at its edges. Windows, sills, lintels and doors are painted on as before, with their
  relief in the normal map and their finish in the ORM (glass 0.06 rough, frames 0.35, handles metallic).
- **glb.** Base colour, normal (OpenGL) and ORM (R occlusion, G roughness, B metallic; one image in both glTF slots,
  half size) per photographic material, stored as JPEG (base q88, normal and ORM q90/q88 at full chroma) in place of
  trimesh's PNG by `glb.name_images`, which names them T_x, T_x_N, T_x_ORM and stores identical maps once (a wall's
  four door colours share one normal map). Interchange (UE 5.8 source, read): normal maps import TC_Normalmap with the
  green channel flipped, ORM linear, tangents by MikkTSpace; no `unreal/` change.
- **Which wall** (`meshes.wall_choices`). OSM tags first (`building:facade:material`, `building:material`,
  `building:colour`; no Uckfield building has one, 2026-12-08, nor any age tag). Otherwise a draw per building, one
  per semi or terrace of like houses (`wall_groups`: touching, ridges within 1 m; stricter than `roof_pairs`, which
  joined a two-storey house to a taller part by their eaves and drew a mixed block as one; not by the highest eaves
  too, which split 14 of 337 semis fitted as mirrored gables; a member's tag is the
  group's, as D60 for roofs). Houses whose highest eaves, every wing's, are at most 6.0 m up (cottages and two-storey
  houses, not three-storey blocks) under a pitched roof: red brick 44 %, tile-hung 14, weatherboarded 8, buff 14,
  white render 12, cream render 8; every other building: red 60, buff 20, white 12, cream 8 (the old 60/20/20 rolls extended, so
  most keep their kind). Tile-hanging and weatherboarding cover the upper storeys and gables over a red brick ground
  storey with the door: a facade texture of the ground storey and three of cladding (a wall the geometry counts three
  storeys on, by a slope at the front, stays clad to its eaves: the review found 1,745 m^2 of facade drawn upside
  down past a two-storey texture; four, not three, as Interchange mips only power-of-two textures), sampled mirrored
  in v, so the plinth below the floor shows brick.
Why: the owner chose photographic CC0 textures (D70); this is the walls' share. Rejected: scaling a photograph to fit a
bay (Bricks085's 2.1 m into 3 m is a 43 % stretch) or a 2-bay tile (a brick seam at every other door); seeding CI
(republished per batch, and CI would not test the fallback); one storey of cladding per tile (the plinth would show
it); deciding cladding by age (no open age data reached; EPC age bands need registration: an owner question).
Consequences, measured on the final build (9 regions, 6,343 buildings):
- Walls: red brick 47.2 %, buff 15.4, white render 12.2, tile-hung 10.9, cream render 7.7, weatherboarded 6.5.
  Touching pitched-roof house pairs: 2,067. Of these, 26 have two walls (1.3 %), all outside a wall group; 0 within one.
  Clad facade area past its texture: 0 (a test on every built region). OSM tags decide none: Uckfield has none.
- Cost: buildings.glb 31.5 -> 159.4 MB over 9 regions (about +14 MB each), all region glbs 244.7 -> 373.9 MB. Every
  region carries the same ~60 maps; the clad facades are 1024 x 4096. A cross-region texture dedupe on import would
  pay (unreal lane). Build time 1,420 -> 1,598 s (both runs shared the PC with other lanes' work).
- Known, not fixed here: brick changes size where two wall pieces meet. Facade UVs fit whole bays and storeys per
  piece (`roofs._wall_bands`); fixed metric UVs are #80, with the buildings lane reviewing window and door moves.
  And wall below a raised floor (more of it since D74) repeats a brick or render facade tile's top, a window's
  head (#83: cut facades at the floor); clad facades are mirrored there and show brick.
- Unverified in Unreal until the unreal lane's check. Its normal-map check lands first: every T_x_N used, mirrored
  tiling as the glb says.
- Roofs, ground and roads follow as batches 2-4. Revisit the shares, the brick's colour and the sets when the owner has
  seen the pairs. Age data (EPC bands by UPRN) would let cottages, not a draw, take the cladding: an owner question.

## D77: A road drawn beside the floor of the sunken lane it runs in goes onto it, stretch by stretch, on a floor line its region keeps
2026-12-09. #19 step (a). `tools/road_floors.py` reads the 1 m DTM across every drawn road (same-named or same-`ref`
ways joined) every 2 m (`floors.sections`) and proposes stretches; each one taken is kept, as its floor line and its
ways' OSM ids, in the JSON of the region whose box holds the line's middle (`road_floors`). Every build moves those
ways onto every region's lines right after the warp (`floors.snap`): a vertex within 6 m of a line and beside it goes
to its nearest point on it, the line's points are added between such vertices, and any other way's vertex at a moved
vertex's place (a junction) moves with it. Each line runs along the floor's centre and leaves it for the road as
drawn at each end (`floors.TAPER_M` 10 m, no steeper than 1:8), so the road joins it without a step.
- A stretch's core: 16 m or more (one miss) of a floor 4-9 m wide, banks over 1 m on both sides within 4 m,
  its centre 1-5 m off the drawn centre, the drawn road's near edge on it (within 0.2 m) and its far edge over 0.5 m
  up the bank. From there it runs on while the floor stays plain (3-9 m wide, a bank over 0.5 m, its offset within
  1 m of the last five taken; up to 12 m of lost floor, a driveway's mouth, is bridged) to where the offset falls under
  1 m. The offset is median-filtered over 14 m and averaged over 6 m.
- Taken, all six the tool finds inside the world: west-park Rocks Road W (82 m, the #19 spot 546636/121727, up to
  3.9 m off, its far edge up to 4.1 m up the bank), Rocks Road E past the school (167 m, up to 4.0 m), Snatts Road
  (90 m, up to 3.4 m); harlands Eastbourne Road S (182 m, the #19 spot 548406/119532, up to 3.5 m; it runs 24 m into
  ridgewood and crosses the seam at E 548455.8, not 548451.6) and N (68 m, up to 2.1 m, by #75's N spot); hempstead
  Bird in Eye Hill and Hammonds Green (B2102, 101 m, the #19 spot 548673/120973, up to 4.0 m). Left: Hammonds Green at
  548811/120891 (outside every region).
Why: OSM draws these roads 2-4.6 m to one side of the floor the LIDAR shows, one edge up the bank, and levelling
across (D66, at most 1 m) cannot put that right. The offsets run smoothly for 60-180 m, not as isolated faults.
Rejected:
- the rule run in each build from its own DTM: neighbours decide differently near a seam (Eastbourne Road S: harlands
  proposes 182 m from 548338/119584, ridgewood, whose DTM ends 64 m past its edge, 168 m from 548349/119576), and a
  road drawn twice at a seam would come apart; a kept line is read alike by both;
- runs of the core alone, with a taper at their ends: the core often ends mid-lane with the road 3-4 m off (Eastbourne
  Road S's ended where one bank falls under 1 m, B2102's where both do), and a taper there runs the road up the bank on
  a diagonal; stretches run on to where the offset falls under 1 m;
- the running offset read over every section, kept or not: a driveway's 16 m floor (offset +7 m) stopped Eastbourne
  Road S 25 m short of its natural end at 548478/119481;
- carrying a junction's move only to ways no line lists (the first version): Snatts Road, listed in its own line, came
  apart from Rocks Road at 546761/121642 in town-centre's build; each line's moves now reach every other way at once;
- London Road at Ringles Cross (ringles-cross 547424/123000-547476/122895, taken in the first version, review): a road
  cutting with a 9-13 m flat bottom (51 of 59 sections wider than 9 m), where the road may lie anywhere across it; its
  line was a 72 m core and two 24 m tapers ending 2.3-4.4 m off the floor, the shape rejected above. It harmed nothing
  (carriageway over 15 deg within 25 m 27 -> 13 m^2) but is #19's general offset, not a sunken lane: the core now
  needs a floor no wider than 9 m.
Consequences (all nine regions at c66d47e's code with and without the snap; `tools/street_ground.py` on the seven
regions near the lines, captured both ways; built meshes within 25 m of each line, `scratchpad\t10\local19.py`; the
review's own scripts in `scratchpad\rv19a`):
- carriageway steeper than 15 / 25 deg (seven regions): 1,131 / 221 -> 797 / 127 m^2; as it was before any shaping
  7,034 / 2,228 -> 6,308 / 1,734; kerbs off by more than 0.1 m 1,324 -> 1,082 m, more than 0.4 m over the road 170 ->
  81 m; paving under the ground 281 -> 252 m^2; vertices lowered more than 1.5 m 975 -> 903;
- per line, carriageway over 15 deg within 25 m: Rocks Road W 122 -> 7 m^2 (over 25 deg 55 -> 0.3), Eastbourne Road S
  87 -> 0, N 20 -> 0, B2102 73 -> 7 (25 deg 39 -> 3), Rocks Road E 100 -> 53, Snatts Road 22 -> 22 (25 deg 1.8 ->
  3.8). On the floor, the carriageway drawn covers every point of each line within its region, at most 0.17 m over it
  (before: five lines 61-94 %, up to 0.88 m over; Eastbourne Road N's 100 %, 0.16 m;
  `test_each_moved_road_lies_on_its_floor`, which so does not pin Eastbourne Road N);
- the cost, west-park: both default pavements (OSM tags none) now cut into the banks of floors narrower than road and
  pavements: Rocks Road W's paving under the ground 11 -> 32 m^2 (deeper than 0.1 m 4 -> 19, the deepest 0.42 -> 0.68 m
  at 546634/121730; west-park's paving under the ground 40 -> 59 m^2, harlands' 103 -> 60); Rocks Road E's paving
  steeper than 1:2 2 -> 10 m^2; paths newly over 1:2 96 -> 104 m^2 and over 30 deg 82 -> 89 m^2. Where a floor leaves
  no room for a pavement, there is likely none (a follow-up: no band there, or one on the bank). Elsewhere: terrain
  newly over 45 deg 158 -> 162 m^2 (harlands 30 -> 32, hempstead 18 -> 20; Eastbourne Road N's south bank);
- every manifest count as before (front doors 6,091) but one tree on Rocks Road E (west-park 4,347 -> 4,346; 119
  trees moved a little, all on the terrain); two harlands houses (w491954576, w491954578) turn their front doors away
  from Eastbourne Road N, now 22.3 m in front instead of 20.2, to Castle Rise behind (21.1 m): from 547898-547903/
  119833-119836 to 547892-547898/119824-119827; a west-park door (546834/121615) 0.20 m taller, its sill 0.01 m higher;
  ridgewood's Hereford Way landmark triangulated anew, its surface as before (no sample of 8,803 over 1 cm); walks
  within 3.7 m of their lengths; ridgewood's viewpoint the-health-boutique snaps 1.8 m onto the moved road; the walk
  legs' seam point on Eastbourne Road and ridgewood's acceptance follow it to E 548455.8; water, rail, decks as before;
  all 15 seams meet exactly (terrain and road tops);
- glbs changed: west-park, harlands, hempstead, ridgewood (town-centre, nursery-lane, ringles-cross: none);
- a kept line is in the frame its ways are drawn in: after an OSM refresh or a new alignment its ends would step off
  the road. `test_each_kept_line_still_fits_its_ways` holds them within 0.05 m (1-6 mm as kept); if it fails, re-run
  `tools/road_floors.py` for that region.
UNVERIFIED in Unreal. Revisit where a shot shows a moved road wrong, and for pavements in a narrow floor.

## D78: No pavement is drawn along a kept floor line whose floor leaves no room for one; the ground stays shaped as for it
2026-12-09. #85. Each kept floor line (D77) also keeps its floor's median width as `tools/road_floors.py` reads it
(`floor_width_m`; the tool writes it, `Region` requires it; the six were taken from their `why` and the tool, re-run,
gives the same lines and widths). Where the room the floor leaves beside its road, (`floor_width_m` less the road's
width) / 2, is under `PAVEMENT_M` (2 m), `streets.no_room` gives the strip along the line out to the road's half width
+ 2.5 m, cut square at the line's ends. No pavement band is drawn in it, any road's (a side road's too), nor a frontage
gap paved up to one; a path crossing it still is. The ground is shaped as before: `Streets.paved_near`, which levels and
grades the ground (D58, D61, D66), faces doors and keeps trees off streets, still holds the bands; only
`Streets.paved`, what is drawn, leaves them out. All six kept lines have no room (floors 4.6-7.5 m, roads 5.5-7 m).
Why: D77 moved six roads onto floors narrower than the road and its two default pavements (OSM tags none of them with
`sidewalk`), so both bands lay on the banks, cut in by at most 1 m each and covered by the bank beyond (Rocks Road W).
A sunken lane that narrow has no room for a pavement. Snatts Road and the B2102 are national-limit (60 mph) lanes, as
is one of Rocks Road E's three ways; Eastbourne Road is 40 mph; Rocks Road W carries no limit. A floor's width is
read once, along the whole stretch, and kept with the line, so neighbours at a seam drop the same bands (D77's lesson);
a line's ways share one width and every region its strip reaches holds one of them
(`test_every_region_a_strip_reaches_draws_it_alike`), so each draws the same strip.
Rejected:
- dropping the bands from the plan altogether (the first version): the ground lost their cut, and the carriageway's
  edge rode up the bank again: Rocks Road W's carriageway over 15 / 25 deg 6.9 / 0.3 -> 23.7 / 11.9 m^2, terrain over
  45 deg within 25 m 6 -> 10 m^2 (Rocks Road E 22 -> 28);
- a band on the bank's top (a raised footway): OSM maps none along these banks, and its ramps down to the road would
  be a new rule; a footway OSM maps is drawn as its own way already;
- a band as wide as the floor leaves (0-0.5 m): a strip that narrow reads as a kerb, not a pavement;
- reading the floor's width in each build from its own DTM: neighbours would decide differently near a seam (D77);
- leaving the frontage gap fill to `paved` (the review): a house within FRONTAGE_GAP_M of a main road's band kept its
  gap paved after the band was gone, a 30 m^2 island 2 m off the road in front of w460995831 (Rocks Road E); the fill
  for what is drawn is now worked out from the drawn bands.
Consequences (all regions at d01a57c's code without and with the change; `scratchpad\t11` m85.py, under_regions.py,
m75.py, mandiff.py; the review's `scratchpad\rv85`):
- paving drawn: west-park 43,710 -> 42,369 m^2, harlands 34,832 -> 33,984, hempstead 27,848 -> 27,480, ridgewood
  20,592 -> 20,461 (2,688 m^2 in all: the bands inside the strips, and
  the gap fill in front of w460995831 just past one); paving under the ground drawn:
  west-park 61.6 -> 22.7 m^2, harlands 60.4 -> 58.8, hempstead 54.1 -> 51.6, ridgewood 0 -> 0; inside the strips, more
  than 0.1 m under: Rocks Road W 17.9 -> 0 m^2 (the deepest 0.60 m at 546634/121730), Snatts Road 3.7 -> 0, Eastbourne
  Road N 0.2 -> 0, B2102 0.1 -> 0 (`test_no_paving_lies_under_the_ground_along_a_kept_line`);
- only roads.glb changed, in west-park, harlands, hempstead and ridgewood; town-centre's geometry and the world
  manifest as before; terrain.glb byte-identical in all nine; carriageway steepness, terrain over 45 deg, doors and
  trees as before (the ground and `paved_near` are unchanged); every seam draws the same paving on both sides
  (harlands / ridgewood at E 548447-548465: both drew the bands before, neither now);
- what is left near the lines is outside the strips: Snatts Road's bands between its line's start and Rocks Road
  (546786/121656, 1.10 m under, as before D77), and B2102's at the world's edge (548749/120979, ungraded, D61);
- kerbs (#75: the swing of the kerb height within 2 m, as built): Eastbourne Road S's and Rocks Road W's #75 spots
  have no kerb now; Rocks Road (west-park) 199 -> 100 m of kerb swinging over 5 cm, Eastbourne Road (harlands) 212 ->
  150 m; Eastbourne Road N's spot (547968/119821, 34 m past its line's end) unchanged, 60 m, the worst 0.23 m;
- the pavements now end square at a line's ends (Rocks Road between its W and E lines, the Snatts Road junction);
  the ground under a band left undrawn is the shelf grading cut for it, now grass.
UNVERIFIED in Unreal. Revisit if a line is kept whose floor has room for a pavement (none yet), or if the owner knows a
pavement on one of these stretches (Eastbourne Road S's bands were not buried: its banks are 0.8 / 1.9 m and grading
had cut them in; asked).

## D79: A ledge the LIDAR does not show is run on to the outline, down to the base at most; a roof is not refused for one
2026-12-09. #79. Refines D50, D63 and D73. A gable or lean-to of the chosen set may end short of the outline with the
flat base showing beyond it (a ledge, D50). Once the set is chosen, such a part is run on to the outline at its own
pitch (`wings._run_on`):
- a gable's eave side becomes its two slopes, the one on that side run on (a catslide, drawn as two lean-tos meeting
  at the ridge, like D73's run-on gable);
- a gable's or lean-to's end runs on along its ridge; a gable drawn as two lean-tos runs on both together;
- a lean-to's low side runs on down its slope.
A slope runs on no lower than the base under the gap: where it would pass under it, only to where it meets it. It runs
on only if all of these hold:
- the fit's samples fit no worse. They start 1 m inside the outline on a 0.5 m grid, so a gap narrower than about
  1.25 m holds none (5 of the 13 first run on, 3 Shepherds Way's among them) and is decided on geometry alone: the
  rim's 1 m LIDAR blends roof, gutter and ground (why the fit leaves it out), and a flat strip that narrow beside a
  pitched roof is no roof. A wider gap holds samples; where they read the lower roof, the ledge stays;
- the side run on is a ledge no more, and `ledges` finds fewer in all (`_closes`);
- its foot stands at least `RUNON_LOW_M` (1 m) up, and an end runs on only over a flat roof no higher than its eave
  (or its ridge would stand through it);
- it hides no wing (#61).
Hips stay as they are: a hip run on is no shape roofs draws. The set is not chosen again, so no other roof moves.

`wings.ledges` (and `_run_on`, which reads sides through the same `_ledge_sides`) counts a side as a ledge when two or
more of its five rays read a gap within LEDGE_M with no other pitched wing just past them. A ray from a point on the
outline or past it reads no gap (before, 4 m: no hit from a point a hair outside), and every ray, whatever it reads,
is tested for a wing past it (before, rays reading 4 m never were). D50 took the median of three or more open rays: two
covered 4 m rays with two at 0 made a 2 m ledge, and a side left the count when a wing came to cover one ray that read
4 m, its strip of base still showing over the other two (3 Shepherds Way's west gable). D63's refusal (`_wall_ledge`)
keeps D50's count (three or more open rays, their median), with the two ray fixes above: on all nine regions it chooses
as before (no roof differs). On the count of two it chose otherwise for four roofs (The Highlands' front gables turned
hips, town-centre 460094886 0.443 -> 0.496).

Why: the new-barn-lane join moved 3 Shepherds Way's outline by 0.09 m, and its fit flipped to a set with a 1.01 m
ledge. The gap lies in the 1 m rim the fit leaves unsampled, so nothing in the fit saw it.

Rejected:
- refusing any set with a ledge, as D63 refuses one from a wall box. Measured on nine regions (41c940c): ledged roofs
  106 -> 1, but 56 roofs fit worse by more than 0.1 m and 24 complex roofs went flat (nursery-lane 430027303 from
  0.390 to 0.698): where every set of wings draws one, only the single roof is left;
- preferring sets without a ledge when one passes: 46 roofs move, 41 of them worse (8 by more than 0.05 m), 11 gain a
  step, and two of #79's three roofs are unchanged (their ledge-free option is the single roof);
- a cost for ledges (D50: the rim is left out on purpose);
- the first version (review FAIL): a slope could end under the base if it stood over it over half the gap
  (`RUNON_BASE_SHARE`), which left the base showing over its foot, a ledge `ledges` no longer saw, and lowered the
  roof's eave (which `meshes.roof_pairs` reads) under the base; `_run_on` read sides its own way; a gable drawn as two
  lean-tos ran its end on half by half. The second (review FAIL): `ledges` still took D50's median, so 3 Shepherds
  Way's west gable left the count with its 0.7 m strip showing, and the count fell by three ledges never run on.

Consequences (roof_report, nine regions, on 61c49fd's inputs (#87's frame); code without the change, with `ledges`'
change alone, and with both; `scratchpad\b10\fit_f87.json`, `fit_c79d.json`, `fit_c79c.json`):
- `ledges`' change alone moves no roof. Ledge records change on 97 roofs; ledged roofs 105 -> 127, ledges 140 -> 188
  (8 roofs lose a false ledge, 30 gain one the median missed).
- The run-on moves 20 roofs, none worse; 2 better by more than 0.01 m: nursery-lane 430027308 0.301 -> 0.255 (its
  0.92 m step gone), town-centre 460204931 0.236 -> 0.226. Ledged roofs 127 -> 115, ledges 188 -> 165; steps over
  0.3 m 231 -> 229; roofs hiding a higher wing over more than 10 % of it (#61) 43 -> 43. `defects` on the 20 finds
  nothing drawn twice and no cracks. Every run-on on real data is a gable's eave side run on as a catslide; 9 Harlands
  Mews' (harlands 442957853, #87's test roof) is one: its cross gable a catslide, the 0.49 m step it left gone, rms as
  fitted.
- #79's roofs: 3 Shepherds Way (new-town 424502950, rms 0.271, as fitted): its 1.01 m ledge is run on; its west
  gable's end keeps a 0.72 m strip over two of its rays (that end run on fits the samples worse). nursery-lane
  430027303 (0.390) draws none, its catslide stopping at the base 0.23 m short of the outline (a strip under
  LEDGE_M). 35 Shepherds Way keeps its two: 1.05 m, where the base stands 0.18 m under the cross gable's eave, so the
  slope would meet it within 0.25 m and leave 0.8 m showing; 0.56 m, on its hip, as before the join.
- Ledges left: 115 roofs, mostly hips' sides and ends, gable ends whose gap the LIDAR shows lower or whose run fits
  worse, and slopes that would meet the base well short of the outline.
- 3 Shepherds Way's dark line down its gable wall (#79's other part) was #78's inward normals, fixed and confirmed in
  Unreal (d01a57c).
- UNVERIFIED in Unreal.

## D80: A front door over its ground stands on a flight of steps or a landing block, not on ground graded up
2026-12-09. #81, the owner's call (2026-12-09): where a door's sill stands over its ground, draw front steps or a
landing under it rather than grading the ground up. D74's sill (the highest ground across the drawn door) stands.
A door whose sill stands more than `steps.STEP_MIN_M` (0.15 m) over the lowest ground across its drawn foot (the
issue's measure) gets a flight (`pipeline/vuckfield/steps.py`, called from `meshes.building_meshes`):
- read from the drawn "door" part (its first two corners are the sill's ends, as `meshes.door_ground` reads them),
  so it follows the door wherever the wall draws it; it runs straight out from the wall, 1.3 m wide on the door's
  middle whatever the door quad's width (the 1 m leaf and 0.15 m each side: a UK front step is rarely much wider than
  the door; textures' batch 2 narrows the quad to 1.2 m);
- a landing level with the sill, 0.6 m deep, then treads 0.28 m deep and equal risers of at most 0.18 m (Building
  Regulations Part M approach steps: rises 150-170 mm, goings 280 mm or more) down to the terrain at the flight's
  foot, as many as it takes the ground falling away from the wall to meet it, at most 8 (1.44 m; the highest sill
  stands 1.12 m over its ground). A pavement or road drawn there lies over the terrain (a kerb's 0.15 m at most, less
  where the kerb caps it), so it buries the bottom tread a little rather than leave a taller last riser;
- level treads; one closed solid, the side profile drawn a tread's column at a time, down to 0.5 m under the lowest
  ground beneath it (`BUILDING_SINK_M`, as walls do): on ground falling across it the low side shows as a plinth;
- hard limits, read on five lines across it: 0.3 m off a carriageway, 0.05 m off any building, its own included. A
  door with no room for even a 0.15 m doorstep before one of them gets none (`front_steps_none`: a door on a party
  wall, or at a carriageway's edge);
- a soft limit, read on each line on its own: 1.2 m of a footway left clear (the world walks run along footways).
  Where the flight does not fit, it is drawn as steep as a private stair may be (Part K: rises up to 0.22 m, goings
  0.22 m, a 0.3 m landing); where even that does not fit, it stops where it must and its last riser takes the rest
  (`front_steps_short`); a door keeps a 0.3 m doorstep (or what the hard limits leave) even where a footway has no
  room for it;
- two flights side by side that would touch (facing within 18 degrees: the doors of semis, a terrace) are each trimmed
  on its own wall at the line midway between the doors, 0.02 m apart, each at its own sill (merging them would move
  one sill, D74's); any pair still touching is counted (`front_steps_touching`);
- material: the street's "paving" (600 mm slabs), in buildings.glb; the textures lane may give steps a stone of their
  own.
Manifest counts: `front_doors_over_ground`, `front_steps`, `front_steps_short`, `front_steps_none`,
`front_steps_trimmed`, `front_steps_touching`.
Why: D74 stands a sill on the highest ground across the door, so where the ground falls across it, or away from the
wall, the door floated (154 more than 0.3 m over the lowest ground across it, 31 more than 0.5 m, up to 1.12 m), and
the facade's texture tiled on below the floor.
Rejected:
- grading the ground up to the sill on the low side (town: a fill against the wall, within D74's cap): the owner's
  call; it would also raise pavements against house fronts that D61/D74 balance;
- steps the door quad's whole width (1.8 m): reads as a platform, and next-door flights collide more (coordinator);
- one shared flight for a pair at the higher sill: it moves the lower door's sill (D74's);
- the first version (review FAIL): the footway read on its widest line (4 flights left under 1.2 m); a doorstep forced
  0.15 m deep onto a carriageway; doorsteps drawn inside the next house where front_door put the door on a party wall;
  earcut's needles along the treads' corners (8 flights, 6 not wound alike); a flight's foot on the paving's height
  (drawn lower where the kerb caps it: last risers up to 0.05 m taller than planned); flights at an angle trimmed on
  one's axis alone.
Consequences (nine regions; building_meshes on its inputs captured from af1b8bc's build (main and #79), every door
drawn and every flight, `scratchpad\b10\measure81.py` on `cap79f\`; Blender pairs `previews\b81\`):
- doors 6,092; standing over the lowest ground across them by more than 0.15 / 0.3 / 0.5 m: 798 / 160 / 30, up to
  1.12 m. 785 flights drawn: 569 a landing block alone, 143 two risers, 33 three, 13 four, 9 five, 8 six, 4 seven, 6
  eight; 10 deeper than 2 m (2.56 m at most); 17 run three or more risers further than their door's own drop (the
  ground falls away from the wall);
- 13 doors get none: 10 on a party wall or with a building within 0.2 m in front, 3 at a carriageway's edge;
- 24 short: 18 doorsteps where a footway leaves no room (0.3-1.16 m of it left), 1 by a building in front, 5 where
  the ground falls away faster than steps (new-barn-lane 1355275717; town-centre 461934044, 473886971, 515082606,
  522971032): 8 risers and a taller last one, a block standing out of the bank (the owner's call is asked);
- 105 flights reach onto a footway; on every line of every one that fits, 1.22 m or more of it is left clear;
- every flight is at least 0.317 m off a carriageway; no two flights touch, so none is trimmed;
- #81's worst doors: hempstead 547903/120761 (1.12 m) 4 risers, among the paving's peaks (#75's); new-town
  547394.7/120458.0 (1.01 m) 3 risers; harlands w431989821 3 risers. new-barn-lane 547380.5/120032.3's door now
  stands 0.06 m over its ground (it has moved since #73's measure): no step;
- 10 doors front_door puts on a party wall (harlands 457748969, hempstead 438332797, 464337217, town-centre 618073233
  and 6 more): a door placement fault of its own (#91), not drawn over;
- the manifest's other counts as before (front doors 6,092).
- Left (#92, the re-review): steps read the terrain, and paving is drawn up to 0.15 m over it, so a landing block
  can lie within a centimetre of the drawn paving (14 of 194 checked), a z-fight risk; the fix is to read the drawn
  ground.
- UNVERIFIED in Unreal.

## D81: Walls at one scale: 3 m bays centred on each run, one storey height per building, facades from the floor, the door at its own; clad houses brick below the first floor; tile-hanging clay-red, weatherboard painted
2026-12-09 (textures lane, #80 #83 #84). Walls batch 2 of D70, on D76's walls.
- **#83: facades are cut at the floor.** Below the floor each outer wall is plain (the plinth). Facades, shopfronts and
  the door start at the floor. Before, the wall down to the sunk base repeated the facade tile's top: a window's head in
  the ground, or whole windows where the floor stood a storey up.
- **#80: one metric scale** (`roofs._wall_bands`, `_frames`, `_bays`, `_building_storey`):
  - u is in 3 m bays along a run, windows centred. A run is outer wall pieces that carry on one another (turning under
    RUN_TURN_DEG 5 deg) and are laid out alike: the same shop band, storey and rows of windows. That joins a gable end
    split at its ridge, an outline's extra nodes, and two wings' fronts in line. A run has floor(L / 3) bays, and one
    more, overhanging both ends, where the margin would show part of a window.
  - v is in one storey height per building (`_building_storey`). The candidates are each wing's own storey (its eaves
    over round(eaves / 2.7) storeys, within 2.0-3.4 m), each wing's tightest fit, and 2.7 m. The cheapest is chosen:
    for each wing, weighted by its roof, the rows it gains or loses plus how far its storey moves, as a share. A wing
    too low for a row (a porch) keeps a storey of its own.
  - Each wing's facade goes up to the storeys whose lintel fits under its eaves, plain wall above. Plain walls share the
    frame, counted from their wing's storey origin (the floor, or a shop band's top).
  - Shopfronts keep whole bays fitted to each piece: their glass reaches to 0.16 m of a bay's edges.
- **The front door** takes the run's bay nearest its point that holds a whole door on its piece. If its piece holds
  none, it takes the nearest such bay on another piece of the run (`_door_run`); only if no piece does is its piece
  laid out alone.
  - It is drawn alone (its door, frame and lintel, DOOR_REACH: 1.2 m wide) at a storey of its own, DOOR_STOREY_M (2.5
    m) at least, so its leaf is at least 1.94 m.
  - The bay's ground-floor window, which the facade tile has there, gives way round it to plain wall at the building's
    storey.
- **The floor follows the drawn door** (`meshes.building_meshes`). D74's sill on the highest ground across the door as
  drawn now applies down as well as up, since the door can be drawn up to a bay or more from its point.
  - It is retried up to DOOR_TRIES (4) times. Where the door flips between two bays (the storey, and with it which wings
    chain, moves with the floor), the floor kept is the tried one whose door stands, least over its ground.
  - The town lane, D74's owner, agreed.
- **#84c:** a clad house's plain walls below its first floor are its ground storey's brick ('ground'), wherever that cut
  runs from wall end to wall end.
- **#84a/b** (`photos.KINDS`):
  - tile-hanging: a brighter orange-red clay (182, 98, 66); 60 % of roof_3's lichen taken to the clay's hue (`paint`);
    occlusion 0.5 -> 0.25; a shadow under each course (`laps` 0.35 over 12 mm);
  - weatherboard: painted (`paint` 1), the target white's hue at every pixel with the photograph's light and shade.
    Its grain carried WoodSiding009's yellow-green.
  - Club-tile bands were considered and not drawn (roof_3 has plain tiles only).
- **The storey seam** (the owner's look at the walls-76 pairs: a lighter course every storey on brick from afar):
  - each tile course is now cut at its own bed joint (`photos._joints`), not on an even grid;
  - before, two courses that are not neighbours in the photograph met at the seam, giving a joint twice as wide;
  - Bricks085's seam joint went from 5 standard deviations lighter than the others to within 1.
Why:
- #80: each piece fitted whole bays and storeys alone, so brick changed size where pieces met (the owner's pairs 08,
  09), and windows stretched with the bay.
- #83: the tile repeated below the floor.
- #84: the review of #76 and the owner's look at its pairs.
Rejected (each tried and measured):
- one storey for the whole town: low wings lose their windows and tall ones get blank bands;
- the main wing's storey for the whole building (the first version): 1,020 wings in 901 buildings lost a row of
  windows, and 707 doors were under 1.71 m;
- runs that need the same cut heights: wings' fronts 0.3 m apart in eaves were laid out apart;
- runs through a wing's wall over a lower roof: windows straddled it (partial windows 142 -> 181);
- a door piece laid out alone whenever its own piece can't hold the door: it cut its neighbours' windows;
- the floor raised only (D74 as it was): 50 sills stood more than 0.1 m over their ground, up to 0.55 m;
- the door notch as 1.8 m of its bay with the door tile's brick at the door's storey: a course mismatch round 3,000
  doors;
- the notch as the door alone, over the facade tile: the bay's window sill and lintel ends showed round every door.
Consequences (measured on the 9 regions' captured `building_meshes` inputs, this code against d01a57c's, with #88's
change (D82) included; `wip-textures/measure2.py`, `compare2.py` on branch `wip/textures-83-80-84`; the reviewer's
scripts in the session's scratchpad `review\`, `review2\`):
- **Joints between wall pieces** (doors aside):
  - texture scale differing by more than 1 %: 139,823 -> 597;
  - courses offset (v) more than 1 cm: 114,182 -> 762;
  - perpends offset (u) on in-line pieces: 67,469 -> 15,293. These are by design: in-line wings with different rows
    of windows keep their courses and brick size, but not their perpends.
  - 41 buildings (0.6 %) keep a porch at a storey of its own.
- **Below the floor:** facade area below v = 0 145,399 -> 0 m^2 (`test_no_built_facade_shopfront_or_door_reaches_
  below_its_floor`). Every old partial window was a window head under a floor: 53,408 -> 130. The 130 left are 5 cm
  slivers of a blanked window's lintel under a low eave (D82), plus the windows beside 36 door pieces laid out alone.
- **Clad area below the first floor:** 1,050 -> 32 m^2. What's left is walls on a lower roof.
- **Shopfront ends cutting a window:** 0 (0 on main).
- **Wings losing a row of windows:** 19 (212 m of 221.6 km of facade); 7 gain one.
- **Windows:** whole windows 125,813 -> 125,500 (D82's buried ones not drawn). The door bay's ground-floor window is now
  plain wall.
- **Doors** (buildings lane: PASS-with-notes):
  - drawn: 6,091 -> 6,093;
  - leaves under 1.71 m: 470 -> 19 (the rest under a low eave);
  - moved more than 1 cm along their wall: 5,033 (median 0.23 m); more than 0.5 m 1,244; more than 3 m 40, most to
    another piece of their run, 16 onto another wing in line (buildings accepted); largest 5.2 m.
  - Two may read as garages: nursery-lane 449273787, town-centre 439592136 (Blender pairs).
- **Floors** (D74's sill, both ways):
  - 2,544 change by more than 1 cm (2,211 down: the drawn door is 1.2 m wide, not 1.5-2.4 m), 658 by more than 5 cm,
    31 by more than 25 cm, 4 by more than 0.5 m;
  - the largest is new-town 622841044, -1.38 m: its old door lay on a bank, and D74 had raised the floor onto it;
  - sills buried more than 1 cm: 23 -> 5 (none over 5 cm);
  - sills more than 0.1 m over the ground across the door: 15 -> 2. The worst is town-centre 456843009, 0.41 m: its
    floor flips between two bays (#93).
- **Open edges:** 30,494 (89 km) -> 2,051 (2.9 km). Main's every door foot was a T-junction. 33 buildings gain 157 m of
  new ones, mostly coincident within 1 mm; 0.5 m of real cracks in 15 (#93).
- **Build:** buildings.glb 159.4 -> 171.6 MB over the 9 regions (D76's), all region glbs 373.9 -> 385.7 MB (more wall pieces: the plinth, cells, runs' joints); a full build 26 min, on a PC shared with other lanes' builds.
- **Owner's answers on batch 1** (2026-12-09, #76):
  - the bricks and cladding read as Uckfield;
  - a ~17 % clad share is right;
  - brick course height may differ between buildings, never within one (one storey per building, above);
  - EPC age bands: hold off, so wall shares stay a draw by building kind (D76).
- D74's floor now follows the drawn door down as well as up (town agreed).
- UNVERIFIED in Unreal until the unreal lane's check, with D82.
  - Befores: `experiments\before-80-83-84-d01a57c\` (11 cameras).
  - Blender pairs: `previews\t80-after\pairs\`, `t80x-after\pairs\`, `t80y-after\pairs\`.
Superseded in part by D105.1 (the front door's bay: read along the run, `_door_on_run` in place of `_door_run`).

## D82: No window is drawn where the ground along its wall stands over its sill: those cells are plain wall
2026-12-09 (textures lane, #88). On houses cut into a slope, the uphill wall's ground-floor windows were drawn in the
bank: 1,417 sills more than 5 cm under the ground on main d01a57c, and 1,601 with D81 alone (floors following their door
down).
- **The rule** (`roofs._buried_windows`; `_wall_bands`'s `blanks`). Along each run of wall pieces (D81), each bay's
  window sill is compared with the highest ground across its reach, sampled at 9 points through
  `building_part_groups(wall_ground=)` on the surface the buildings stand on.
  - If the ground stands over the sill, that window is not drawn, nor any in the rows below it in that bay. A cell of
    plain wall (BLANK_MARGIN_M round the window's reach) runs from the facade's foot to the top of the last such
    window, DOOR_HEAD_M under the facade's top at most.
- **How the cell is drawn.**
  - It is a notch in the facade, like the door's; the band below takes its corners.
  - On a clad house it is brick below the first floor and cladding above, and the facade's sides take that cut.
  - Every share of a cell is drawn, even 2 cm of a window across a joint (the review's case).
  - A share reaching a joint between two pieces of one wall adds its top to the joint's heights, so both pieces meet
    without a T-junction.
- **Not judged:**
  - windows over a shop band;
  - pieces laid out on their own (D81's door fallback), which judge only their own whole windows;
  - the door's bay: its ground-floor window is plain wall round the door anyway (D81), and the door stands on its
    ground (D74).
Why: of #88's options, this is the one in the facade layout. Where the ground stands against a wall, a real house has no
window into it. Rejected:
- cutting the ground back from uphill walls (town's): it changes terrain under paths and gardens. Town may still cut
  up to 0.5 m if the owner finds the blank walls wrong.
- split-level floors (buildings'): the largest change.
Consequences (captured inputs, 9 regions):
- **Whole windows' sills more than 5 cm under the ground:** 1,417 (main) / 1,601 (D81 alone) -> 0; the worst was 3.23 m.
  `test_no_built_window_has_its_sill_under_the_ground` checks the built buildings.glb against terrain.glb, 5 points
  per sill: none more than 5 cm under.
- **Windows not drawn:** 1,759 (whole windows 127,259 with D81 alone -> 125,500).
- **Lintel slivers:** where a cell is capped 5 cm under a low eave (single storeys whose lintel meets the eave), that
  much of the blanked window's lintel stays; most of the 130 partial windows are these.
- **Open edges:** none added (the reviewer's fuzz: 1,200 houses on banks; all 326 real buildings with cells).
- **Tests:** banks along both axes, clad and not, cells at joints, a window across a joint, the run's ground along x,
  just over the sill, and two rows deep.
- The buildings lane reviews the window changes with D81's.
UNVERIFIED in Unreal until the unreal lane's check (one check with D81). #88's five worst: town-centre 429376034,
473886971, 460094880, new-barn-lane 1355275716, hempstead 464603930.

## D83: Front steps are planned on the ground as drawn, paving included; a flight ends where a pavement meets it
2026-12-09. #92. Refines D80. A flight's ground is the ground as drawn (`steps.DrawnGround`): the terrain, and over it the
street surfaces read from roads.glb's own top faces (build.py hands building_meshes the road meshes it has just made).
The paving is draped on the terrain's triangles a kerb's height over it, lower where the kerb caps it, so its triangles
give its height exactly.
- Whether a door needs a step (`steps.over`) reads the terrain on the wall as before and, where higher, a street
  surface READ_M (0.05 m) out from it (paving drawn up to a wall ends on it). The flight's foot reads the drawn ground,
  so on paving the last riser stands on the paving; the solid's foot still runs under the terrain.
- A flight ends where it meets a pavement (`_met`): at the first reading under a tread where a street surface stands
  within `CLEAR_M` (0.03 m) under its top, or over it, on 3 of the 5 lines across it (`MEET_LINES`), the tread ends at
  the reading before, however shallow (a landing so cut fills the strip between the wall and the pavement). Met at the
  first reading, no step is drawn (`front_steps_none`).
- Equal risers under `RISE_MIN_M` (0.05 m) are no step: the ground has come up to meet the flight, which is then one
  landing to there (the drawn paving made one flight a landing and a 4 mm step).
Why: planned on the terrain alone, a landing block over paving drawn 0.15 m over the terrain stood within a centimetre
of it (the #81 re-review: 14 of 194), a z-fight risk; D80's "the paving buries the bottom tread a little" did not hold
where the kerb caps the paving. In Unreal (the unreal lane's befores on 946da0e's level, each bottom tread shot twice:
at most 12/255 apart, identical means) there is no flicker in still shots; what shows is interpenetration: at new-town
w453815106 the paving slopes across the bottom tread and buries its left part, at town-centre w459236776 it cuts through
a small flight and leaves it half sunk. #92's goal is that interpenetration (both gone in the Blender pairs); a moving
camera could still flicker, which a walk past in Play would settle.
Rejected:
- a meet on any one line: where paving rises steeply across a flight (along the wall) it reaches a tread on one or two
  lines; ending the flight there took the flights from 10 doors, among them #81's worst (hempstead w459236798, 1.12 m
  over its ground, 7 risers). A surface steeper than 1:10 crosses a tread along a line, as the terrain does at every
  door on ground falling across it (D80);
- reading the terrain 5 cm out too: 21 flights appeared where the terrain falls steeply right at the wall, not #92's to
  change;
- dropping a landing cut shallower than 0.15 m (`LANDING_MIN_M`): 15 doors lost their landing and kept a slot of lower
  ground between the wall and a pavement at their sill's level;
- a fixed gap kept by moving a tread: the landing is level with the sill (D74), and lower treads keep equal risers.
Consequences (nine regions; building_meshes on inputs captured from 946da0e's build, the drawn ground read from that
build's roads.glb; door by door, `scratchpad\b11\run92.py`, `cmp92.py`; the built glbs measured by `m92.py` and
test_steps' `flush_treads`; a full build of the change gives the same counts region by region;
Blender pairs `previews\b92\after\pairs\`, at the unreal lane's eight before-cameras):
- doors over their ground 798 -> 743; flights 785 -> 729; short 24 -> 7 (the 5 capped at 8 risers down a bank
  unchanged, the owner's question); none 13 -> 14;
- door by door: 702 flights as before; 54 doors within 0.15 m of the paving at the door now get none (a landing block
  on paving, or a flight whose first steps stood over a pavement falling away from the wall: a town-centre terrace at
  E 547751-547888, N 120715-120753); 26 landings cut back to a pavement (to 0.05-0.55 m); 8 flights with fewer risers
  (#81's worst door 7 -> 4); 5 with their treads moved, the issue's two doors among them; 2 meet a pavement at the
  first reading (ringles-cross w579032423, town-centre w459236772);
- treads within 2 cm of a street surface over more than 5 % of their top: 82 -> 10; standing within 2 cm over one
  within 1:10 of level: 13 -> 0; within 1 cm of one, over or under: 17 -> 0. Of the 10 left, 9 cross paving steeper
  than 1:6, and one lower tread (town-centre w459236815) has paving 1.9-2.0 cm over a corner of it (8 %, 2 of 5 lines);
- the manifest's other counts as before (front doors 6,092).
- On main with textures' walls batch 2 (15a8b0b, D81: the floor follows the drawn door down too, so far fewer
  doors stand over their ground), on the same captured inputs: doors over their ground 321 -> 298, flights
  316 -> 292, short 6 -> 3, none 5 -> 6; 287 flights as before, 22 landing blocks on paving gone, 6 landings cut
  back, 2 with fewer risers, 1 with its treads moved, 2 meeting a pavement at the first reading; treads standing
  within 2 cm over level paving 6 -> 0, within 1 cm of it 6 -> 0. The full build of this tree gives the same counts.
- UNVERIFIED in Unreal.

## D84: A front door drawn against a building goes to the house's next best wall
2026-12-09. #91. Refines #0026's front_door. `meshes.front_door` picks the wall with a street straight out from its
middle, and that ray runs on through the next house: it put front doors on party walls (the long side walls of
terraces and semis), drawn against the next house's wall where nobody can see them. Now building_meshes reads the
drawn door: where a building, another or its own outline, stands within `FRONT_CLEAR_M` (0.2 m) straight in front of
it anywhere across a step's width (`steps.WIDTH_M`, 1.3 m on its middle; `_walled`), front_door picks again past that
wall (`skip`), and the building is drawn again with the door there, until a door is free. Picking again, a wall faces a
street if one lies straight out from a quarter, the middle or three quarters along it (`REPICK_AT`), and the door goes
there. With no free wall, the door stays where it was, counted (`front_doors_walled`); `front_doors_moved` counts the
rest.
Why: #81's steps found 10 such doors (a doorstep had no room before the next house); counted on the drawn doors they
are 322 of 6,094. Rejected:
- testing the wall at the door's point before drawing: the wall draws the door in its bay, not at the point (#73's
  lesson), and textures' batch 2 moves doors within their wall;
- reading every wall from several points in every front_door call: it would move doors that are not walled;
- the quad's whole width (1.8 m) for the test: it counted the same doors (a staggered terrace's next front stands
  within 0.2 m of a quad's edge no more often than of its step).
Consequences (nine regions, building_meshes on inputs captured from 946da0e's build, on main's code with D81 and
D83 (15a8b0b + #92); door quads read from the built buildings.glb, `scratchpad\b11\m91.py`, `a91.py`, and
test_facades' `drawn_against`, which reads buildings.glb alone):
- doors with a building within 0.2 m straight in front: 322 -> 1 (town-centre w460210757, no free wall); 321 moved
  (ringles-cross 90, town-centre 86, hempstead 47, harlands 34, new-town 33, nursery-lane 20, west-park 11); front
  doors 6,094 as before, none lost;
- where the moved doors face (296 read on the drawn doors): a public road 62, another road 70, a street or footpath
  80, nothing within FRONT_REACH_M (25 m) 84: those houses' free walls face gardens or yards (their only walls facing
  a street are shared). Of the 84, 7 have a free stretch facing a street that the three readings miss (the drawn bay
  stands off the point read);
- floors move with the door (D81: the floor follows the drawn door): by more than 0.3 m for 40 houses, at most 1.34 m
  (town-centre);
- front steps: doors over their ground 298 -> 314, flights 292 -> 311, none 6 -> 3 (the party-wall doors among them),
  short 3 -> 3.
- UNVERIFIED in Unreal.

## D85: Levelling cuts open ground beside a street by up to 2.5 m; 1 m near buildings, water, decks and no-room lanes
2026-12-09. #75; amends D66's limit for cuts (fills stay at 1 m). `streets.levelled` cuts each corner of a terrain
triangle that holds carriageway or a pavement down to the street's level by up to `LEVEL_CUT_MAX_M` (2.5 m). The limit
is `_cut_limit`:
- 1 m (`LEVEL_MAX_M`, as D66) within `HOLD_M` (5.7 m, two cells and their diagonal) of a corner of a building's,
  water's or a deck's triangles (`walls`, `spare`), and within a cell of a no-room strip (D78, now kept on the plan as
  `Streets.no_room`);
- growing to 2.5 m over `TAPER_M` (4 m) past those.
Grading (D58, D61) and the banks (D66) run on that as before. A corner can now go down by up to 3.5 m in all
(levelling, then 1 m of grading behind a pavement).

Why: where a bank stands more than 1 m over the street inside the triangles that hold the road's edge and its
pavement, those corners stayed up. The road's edge, the kerb (whose cap reads the levelled ground) and the pavement
then tilted up to them on the 2 m grid. At Eastbourne Road N (harlands 547994/119807) the kerb swung between 0.05 and
0.48 m along 50 m, and the pavement's back edge ran under the bank in a sawtooth.

Rejected (each measured from the same captured inputs, `tools/street_ground.py`; harlands and hempstead unless all ten):
- **Grading deeper** (`GRADE_MAX_M` 2): kerb swinging over 5 cm 852 -> 854 m. Grading may not lower a corner of a
  carriageway's triangle below the road's lowest point in it (D61), so the road's edge stays tilted.
- **Cutting 4 m:** 599 -> 571 m against 2.5 m. Not worth a deeper notch.
- **No hold near buildings** (the first version): through the kerbs' caps, the paths' slopes and the banks it still
  moved what houses stand on. At the Framfield Road terrace (hempstead 547903/120761) a house's ground moved by 0.61 m
  and a door's by 0.12 m.
- **Holding only the building's own corners:** a corner cut deep beside one held up tilted the kerb between them
  (0.12 -> 0.71 m there).
- **A hold without a taper:** the limit jumped from 1 to 2.5 m within a cell. Snatts Road, past a no-room strip's
  end (546795/121658): a kerb swinging 0.34 m, now 0.15 m.
- **Paving a frontage gap only where its ground is within 1 m of the street's** (for the Framfield terrace): judged
  per merged gap, it dropped 1,098 m^2 of town-centre forecourts where only one end of a gap climbs. The terrace is
  #97 (a retaining edge, or no pavement there).
- **Holding building, water and deck corners at a 1 m-rule pass's heights** (a second shaping pass, mixed in): on the
  real data it changed nothing once the hold was there (the review), so it was taken out.

Consequences (ten regions, captured inputs, main's rule -> this; the review reproduced the first version's):
- kerbs, every 0.5 m along the 98 km of carriageway edge with paving beside it:
  - swinging over 5 cm within 2 m: 2,283 -> 1,684 m; over 10 cm: 592 -> 399 m;
  - off KERB_M by more than 0.1 m: 1,064 -> 483 m;
  - Eastbourne Road (harlands): 156 -> 71 m swinging, worst 0.22 -> 0.18 m; Castle Rise 58 -> 28 m (0.52 -> 0.13);
    Snatts Road 55 -> 9 m; Rocks Road (west-park) 90 -> 64 m;
- carriageway steeper than 15 / 25 deg: 900 / 142 -> 689 / 120 m^2;
- paving under the drawn ground: 211 -> 129 m^2; more than 1 m under: 3.9 -> 4.7 m^2 (Regency Terrace, town-centre
  547510/121796, 1.18 -> 1.45 m deep: #67's raised paving, its kerb now lower);
- terrain newly steeper than 45 deg: 164 -> 238 m^2 (the banks behind the deeper cuts); over 60 deg 2 -> 0;
- vertices lowered more than 1.5 m: 914 -> 1,716;
- what stands on the ground (the built glbs, region by region, against main's build):
  - buildings.glb, water, rail and building landmarks byte-identical in every region; every door and step count,
    viewpoint and landmark as main's; one walk moves, west-park's rocks-road, by at most 2.3 cm in height;
  - trees are re-seated on the drawn ground: 82 trunks' ground moved more than 0.3 m, the most 1.44 m (Castle Rise);
- seams: both regions shape every seam vertex alike (|dz| = 0); nothing moves past the world's edge; inside the
  no-room strips the ground is as main's.

Not met: #75's done-when (no kerb swinging over 5 cm within 2 m along Eastbourne Road, Rocks Road and the Framfield
terrace). What still swings is:
- where the fill side is held at 1 m (Rocks Road W 546190/121588, 0.49 m);
- next to houses and water (by design);
- where two streets meet on a slope;
- the terrace (#97).
28 m of kerb swings newly, at the holds' edges, against 628 m that no longer does.

UNVERIFIED in Unreal. Revisit LEVEL_CUT_MAX_M if a shot shows a cut bank too tall beside a street, and the hold if a
kerb next to a house reads wrong.

## D86: A front door's sill stands on the ground as drawn, paving included, at the door and over a doorstep in front
2026-12-09. #94. Refines D74 (town agreed, with conditions) and D81. `meshes.door_ground` read the highest terrain across
the drawn door; now it also reads the ground as drawn (`steps.DrawnGround`, D83: the terrain and the street surfaces
drawn on it, read from roads.glb's own triangles, kerb caps included) at the same 9 points across the door, from
`steps.READ_M` (0.05 m) out to a doorstep's depth (`DOORSTEP_M`, 0.6 m, D80's landing): the sill stands on the
highest terrain there, and `steps.CLEAR_M` (0.03 m, D83's) over the highest street surface, so a landing under it stands
clear of the paving. The floor follows it as D81's loop has it. Floors only: the ground stays as D74 leaves it. Where the floor raised to it leaves the door no storey
under the eaves, the floor goes to the terrain's sill as before (`doors_on_terrain`), and failing that the door stays
where it was (`doors_kept_low`, D74). D80's flights then fill under a sill that stands over the ground at the wall.
Why: drawn paving lies a kerb's height (0.15 m) over the terrain, so where it runs up to a door the paving buried the
door's foot; with D81's floors following the drawn door down too, 424 doors by more than 5 cm, 291 by more than 15 cm
(36 before D81). And ground raised against a wall (D74) is spread over the 2 m grid, so it climbed over the sill within
a doorstep of the door (16 doors by more than 0.3 m, up to 0.55 m; town's Q2: no flattening there, it would undo D74).
Rejected:
- the terrain plus 0.15 m: the paving is lower where the kerb caps it (town's condition: read what draws it);
- the paving at the door alone (5 cm out): the 16 doors whose ground climbs within a doorstep stay buried in front;
- keeping a door low where the drawn sill leaves no storey (the first version): one door, hempstead w782453252, then
  stood 0.23 m under even the terrain's sill;
- the sill level with the highest paving in front (the first build): the landings D80 then drew under raised sills lay
  on that paving, 29 treads within 2 cm over part of a pavement and 21 within 1 cm (#92's test failed in nine regions).
Consequences (ten regions; the full build of this change against building_meshes on its inputs captured from main
at 990e851 (D84, #91; D85, #75: the same counts as before #75): `scratchpad\b11\m94.py` sills by building, `paveover.py`, `seam94.py`, test_steps'
`flush_treads`; test_facades' `buried_doors` reads the glbs alone):
- front doors 6,181 -> 6,181, none lost; new-town w454072647 (Garden Cottage) keeps its door, raised 0.45 m;
- drawn paving at the door over the sill by more than 1 / 5 / 15 cm: 475 / 430 / 295 -> 2 / 2 / 2, doors left on
  the terrain's sill (3 in all: hempstead w782453252, ridgewood w452763311 and one more); drawn ground within a
  doorstep over the sill by more than 0.3 m: 16 -> 2, both on the terrain's sill;
- floors raised by more than 1 / 5 / 15 / 30 cm: 2,475 / 1,143 / 587 / 18 doors, at most 0.58 m (harlands
  w454072659, its paving's peak); 1 lowered (D81's loop settling in another bay);
- D80's flights: doors over their ground 317 -> 719, flights 314 -> 712 (most of the new ones a landing block
  filling under a sill raised to the paving or ground in front, cut back to a pavement where it meets one, D83),
  short 3 -> 21, none 3 -> 7; treads standing within 2 cm over level paving 0, within 1 cm of it 0 (#92's test);
- seams (D22: a building is drawn by one region): 60 doors' doorsteps reach past their region's edge, 11 of them
  onto street surface the neighbour draws, which this region's drawn ground cannot read (it is cut at the edge);
  those 11 may stay up to a kerb's height under that paving. A known limit (accepted by the coordinator).
- UNVERIFIED in Unreal.

## D87: Photographic roofs, their courses from each slope's eaves; no tiles under 12 degrees, felt or profiled sheet there; ridge and hip caps a part of their own
2026-12-09 (textures lane, #95). Roofs batch 3 of D70, on D76's sets and tiles. Which roof is clay, slate or felt is
unchanged (D35, D39, D60; felt for flat roofs and every flat part of a roof).
- **Sets** (`photos.py`, sources.md, CC0):
  - clay: Poly Haven ceramic_roof_01 (plain tiles, weathered), a weathered red-brown (134, 68, 50) darker than the
    brick under it, most of its moss's tint taken to the clay's; roof_3 stays the tile-hanging's, so a house's roof
    and walls share no pixels;
  - slate: Poly Haven roof_slates_03, dark blue-grey (72, 75, 82), roughness 0.72;
  - felt: Poly Haven bitumen (rolls, laps about 1 m apart), weathered dark grey;
  - profiled sheet: ambientCG CorrugatedSteel005, its ribs in the normal map, painted goosewing grey (146, 151, 150).
  - Rejected: Poly Haven roof_tiles (ribbed, not plain), ambientCG RoofingTiles011-015 (flat procedural images),
    clay_roof_tiles_03 (large decorated tiles).
  - No CC0 set of ridge tiles exists (both libraries searched). Caps are drawn (`textures._ridge`): half-round tiles
    450 mm long, a mortar joint at each and their bedding at the foot, the round in the normal map; red clay over clay,
    dark grey (blue-black clay) over slate (the owner's question: red on some Victorian slate roofs?).
- **Tiles.** Both roof photographs have a ridge band at their top and do not tile up and down. Their courses are found
  where they are (`photos._found_joints`: the darkest rows, the shadow under each course's lower edge, within
  `Kind.span` of the image) and rebuilt course by course as D76's bricks: clay 20 courses of 110 mm by 2.2 m, slate 11
  of 200 mm by 2.2 m, each tile starting at its foot; felt 8 x 8 m and sheet 2.5 x 2.5 m (one photograph exactly, so its
  ribs wrap) at their photographs' scale.
  - Where two courses that are not neighbours in the photograph meet (its courses come round again), each is carried
    on past the cut in the crossfade, its rows as well as its columns: the slate tile's wrap joint differed 23 from row
    to row against at most 10 for any other joint, now 5.2; clay's mid-tile join 28 -> 15.5.
  - The clay photograph's tiles are taller than wide (a UK plain tile shows 165 x 100 mm): drawn 1.4 times as wide
    (`Kind.stretch`; Blender pairs: wider tiles, nothing smeared at 20 m).
- **UVs** (`roofs._roof_uv`): u level along the eaves; v the distance up the slope from the face's own wing's eave line
  (its rise over the sine of its pitch), not from a line through the origin, so every slope starts with a whole course
  at its eaves and a wing's slopes of one pitch meet course for course at their hips. A flat piece (its plane's, within
  0.06 deg) is laid in its wing's frame: felt's rolls along the building.
- **Low slopes** (`roofs.LOW_PITCH`, 12 deg; group `roof_low`): plain tiles need about 35 deg and slate about 20, so a
  slope under 12 deg is felt, or profiled sheet on a building over 200 m^2 that is no house (`meshes.METAL_MIN_M2`:
  supermarkets, schools, units). They were 13 % of the tiled area: 0.5 % of houses', 49 % of other buildings'.
- **Caps** (`roofs.ridge_caps`, `_caps`, `_creases`): a part of their own, apart from `building_part_groups`' shell;
  no roof or wall vertex moves and none is added.
  - A crease is a line two tiled slopes share at one height, their normals at least 20 deg apart, each slope falling
    away from it on its own side, read right beside it: ridges and hips; not valleys, steps, a change of pitch where
    both fall the same way (a catslide's kink), or pieces of one plane. Read on the slopes' shared boundary, since a
    slope in pieces is split at other points than its neighbour.
  - Each slope gets a band 0.16 m down it along each crease line, mitred where a ridge turns into a hip, clipped to the
    slope, 9 cm over the roof at the crease and 2.5 cm at its foot. The two slopes' bands meet on the crease with the
    same u there (along the crease from the origin), so the tiles' joints line up. The band's outline, off the crease,
    is closed down to the roof (a gable's or a hip's end, its foot). A crease line under 0.3 m gets none.
Why: the owner chose photographic textures (D70); this is the roofs' share. The coordinator chose raised caps (not
none) and felt or sheet under 12 deg. Rejected:
- caps painted on the roof faces: one UV set cannot carry a repeating tile and a band along a crease;
- caps in `building_part_groups`' dict: every shell test (watertight, drawn once) joins its parts, and caps are open;
- one course origin per semi or terrace: the two halves' roofs stand 12.5 cm apart at the party wall (median; 6 %
  within 1 cm), so no origin lines their courses up (21 % within a tenth of a course; 22 % on main).
Consequences (10 regions; captured `building_meshes` inputs, scripts in the session's scratchpad `s4\scripts\`; the
reviewer's on the built glbs in `s4\review\`):
- Area: clay 226,432 m^2, slate 289,758, felt 52,276, sheet 68,241 (112 buildings; 95 smaller ones or houses take
  felt on low slopes). Every tiled triangle 5 cm wide or more: 1 m a metre at the tile scale, courses level.
- UVs: of 23,868 tiled slopes none goes below v = 0, and all 16,757 that reach their wing's eave start a course
  there. About 1 % of open eave length (the review's 450 m, where a slope's foot is not its wing's eave line, e.g. a
  wing's box past the outline) starts mid-course.
- Caps: 62.1 km of crease on 6,042 of 6,362 tiled buildings, capped on 6,041 (one has only creases under 0.3 m);
  28,500 m^2 of cap. No two buildings' caps overlap (party walls included); none floats, sinks or crosses an eave
  (buildings' review). 423 buildings have a cap end 5 cm or more inside a higher slope or a step: a lower ridge running
  into a higher roof, closed by a mortared end. #79's catslides and D73's run-ons are capped along their ridges (9
  Harlands Mews, harlands 442957842, nursery-lane 430027303 and 430027308, new-town 424502950, town-centre 460204931,
  ringles-cross 874824086, west-park 424326289).
- Two reviews:
  - the reviewer (FAIL, then PASS-with-notes) found 12 % of creases uncapped (a union's ring turned), caps in valleys
    and on pitch breaks (judged from a point anywhere in a slope), felt smeared on flat pieces tilted 1e-5 by rounding,
    and a house all sheet;
  - buildings (FAIL, then the fix) found half-caps: the band's side was read off a merged line's first segment by a
    1 cm probe, and an undirected merge could start a line beside a neck of the slope; the merge is now directed.
  - After both, by the reviewer's measures on the drawn roofs: caps in valleys 0, one-sided 12 m, on a change of pitch
    19 m, uncapped convex creases 110 m (the largest checked: false hits); buildings' open cap edges 115.7 -> 67.6 m
    (apex notches, short slots at junctions). The rest is #100.
- Walls, facades and every roof triangle are as on main (buildings: byte-identical on the same inputs); only materials
  and the caps differ.
- glb: buildings.glb 186.2 -> 220.6 MB over the 10 regions (+3.4 MB each: about 20 new maps), all region glbs
  404.7 -> 439.4 MB. A full build 21 min at below-normal priority beside an Unreal check.
- UNVERIFIED in Unreal until the unreal lane's check. Befores: `experiments\before-95-5886c88\` (10 cameras). Blender
  pairs: `previews\t95-after\pairs\` (against main's build), `t95-vA\pairs\` (the stretch).

## D88: A pavement that ends with nothing past it ramps down to the road over its last 1.5 m
2026-12-09. #89. Where a pavement band ends and nothing is carried on past it, its top falls from the kerb's height
(LIFT_PAVED_M) to the road's (LIFT_CARRIAGEWAY_M over its ground) over its last `streets.RAMP_M` (1.5 m, 1:12.5), as
a dropped kerb does: no kerb face across the end, and the kerb beside it runs down to nothing.

What is an end (`streets.band_ends`, kept on the plan as `Streets.band_ends`, as chords with the band on their left):
- the drawn paving's rim along a line a band was cut square on: its own ends (`band_caps`), or a no-room strip's
  edges (D78);
- off the carriageway, with no carriageway END_PROBE_M (1 m) past its middle (a side road's mouth);
- no drawn paving anywhere in the strip END_PROBE_M past it, nor END_SIDE_M (0.1 m) to either side of that strip
  (the pavement carries on beside it);
- and not one of two ends facing each other within NOTCH_M (8 m): those are the sides of a notch at a bend (#101).

What ramps (`streets._ramp_share`, read by `_ramped` in `surface_mesh`):
- only the band behind an end: the strip RAMP_M deep behind its chord;
- the ramp's sides rise back to the full lift over END_TAPER_M (0.5 m), beyond END_SIDE_M past the chord's ends;
- the skirt follows the top, so the kerb face shrinks to nothing at the end;
- grading (D58, D61) takes the same share of what it leaves behind a pavement (`VERGE_M`, and `_just_enough`'s
  `LIFT_PAVED_M - SHOW_M`). At an end the grass then lies at the pavement's ground, 3 cm under the ramp's top, as
  beside a road's edge.

Why: a band stopped as a block 0.12 m over the road, its kerb face showing across the end. This showed at #85's Rocks
Road strips (546745/121647) and at every dead end.

Rejected:
- **A probe at the end's middle only** (the first version). 12 of 615 ends were places where the pavement carries on,
  and ramping them dipped a pavement that goes on:
  - North Row's step where the road narrows from 4 to 2 m (town-centre 547446/121746);
  - wedge gaps at bends (Mallard Drive, Bullfinch Gardens);
  - a footway leaving from a band's end corner (Farriers Way, Downsview Crescent, Downland Copse);
  - Oak Tree Court's band running on into a mapped sidewalk.
- **Ramping everything within RAMP_M of an end.** It lowered 24.7 m^2 of paths and other paving town-wide besides the
  bands' own ends, up to 2.9 m^2 at Lashbrooks Road (west-park 546611/121479), where a path passes a turning head.
- **A ramp with hard sides, grading as before, no notch rule** (the reviewed version, PASS-WITH-NOTES):
  - 12 cm creases inside the paving where a footway touched a ramp's side (4 spots, town-centre 547083/121949);
  - grass up to 7 cm over a ramped end (5 ends, town-centre 547306/121770);
  - both sides of 4 notches at bends of 20 degrees or more ramped (8 chords, nursery-lane 547665/119922).
- **Leaving it** (#89's other option): every one of the ends showed the block.

Consequences (ten regions; main d7b9ad7 -> this, both built from the same inputs):
- 595 ends: 570 a band's own end, 25 at no-room strips.
- Read on the built roads.glb and terrain.glb (scratchpad s14 `glbends.py`):
  - the kerb at an end, more than 2 cm: 591 -> 5 of 591. Four are a 1:3 cross-slope read across 18 cm (within
    2 cm either side of the kerb they meet); the fifth is Snatts Road's strip end, on a bank (3.6 cm: the cap's
    PAVEMENT_RISE_M);
  - the face across an end, more than 2 cm over the road's own edge: 595 -> 0 (the worst 2.0 cm);
  - every paving face that runs across a band towards the road and shows over 8 cm, counted whether or not the rule
    found an end there: 3,024 -> 1,907 m. Of those at ends: 1,121 -> 10 m. The rest are notches (#101), driveway
    mouths and paths;
  - the ground just past an end over the ramp's top, by more than 1 cm: 2 -> 3. Two are no-room strip ends whose back
    corner was already in a bank that the hold (D85) keeps; the ramp takes them 12 cm deeper (Eastbourne Road N,
    harlands 547931/119838, 0.07 -> 0.19 m; Snatts Road, west-park 546797/121660, 0.45 -> 0.57 m). The third is
    Lewes Road's bridge band (#42), 1 cm.
- What stands on the ground (buildings.glb, terrain.glb and trees.json against main's build):
  - four front doors' sills come down onto the ramped paving their doorstep reads (D86): harlands 548243/119791
    -9.2 cm, ridgewood 547314/119484 -6.2, town-centre 547368/120798 -4.6, ridgewood 547376/119225 -3.7. Two more
    move under 1 cm;
  - two short flights go, at harlands 548243/119791 and town-centre 547368/120798, whose doors now stand on their
    ground (front_steps 133 -> 132 and 192 -> 191);
  - no other door, flight or wall changed; door counts are as main's;
  - terrain: 17 vertices lowered, none raised, at most 0.27 m, all within 6 m of an end (town-centre 10, west-park 4,
    hempstead 2, ringles-cross 1);
  - one tree re-seated (west-park); water, landmarks and the world manifest as main's.
- Seams: every seam test passes; both neighbours keep the ends ENDS_REACH_M (8 m) past their edge, so they ramp and
  grade a seam vertex alike.

Not met, and left as on main:
- notches at bends keep their block faces (#101);
- a band ending at a driveway's mouth keeps its kerb against the driveway (Forge Close's slab): a vehicle crossover
  would be its own rule;
- a dead end where a footway runs off beside the end is not ramped (Farriers Way, new-town 547255/120595);
- the pavements beside a bridge's deck lie on the ground under it (#42), and their ends are ramped as found.

UNVERIFIED in Unreal. Revisit if a ramp reads wrong at eye height, or if #42 puts pavements on decks or #101 closes
the notches (their ends then change).

## D89: The Unreal check has three tiers: a contract test every push, a quick world-level check per batch, a full check daily; cameras are committed with each change
2026-12-09. #103; refines D47 and D57. The owner: checks were too slow to run often (a batch cost 55-70 min of
Unreal, plus befores and afters in editor runs of their own).
- **Tier 1, every push, no Unreal:** `pipeline/tests/test_unreal_contract.py` reads the built glbs (its own reader,
  `unreal/Scripts/glbs.py`; all 10 regions in ~7 s) and predicts what the editor's checks catch: bounds and triangle
  counts as the manifest gives them, degenerate triangles under 0.5 %, material and map naming (M_x shows T_x; normal
  maps T_*_N; occlusion and metallic-roughness one T_*_ORM), one wrap per material, power-of-two images, UVs within
  8,192 tiles, unit normals and few flipped corners on triangles 1 mm high or more, vertex colours in 0..1. It skips
  with VUCKFIELD_TEST_BUILD=0 and when build/ is older than any pipeline input (file times). Faults already filed sit
  in a strict KNOWN table (#104).
- **Tier 2, `build_headless.ps1 -Quick`, per batch:** the pipeline as `-Changed`; in the editor the world level only:
  the regions it lacks imported again (against what it was last built with, `verified.json` "level"), placement and
  map checks, the world viewpoints near them (D57's selection), a 150 m smoke walk (spawn included). No region level,
  shot or walk. Recorded as quick-verified ("quick", "level"): the region levels' records and D57's world record keep
  vouching only for what a full or changed run checked.
- **Tier 3, `-Full`, daily (at the coordinator's call, at least every 24 h, and whenever `unreal/` changes):** every
  region level and the world, every shot and walk. Walks run at 5x; a walk that fails at 5x is walked again at 3x,
  whose result stands (D47 rejected faster walks as a different test: 3x stays the test). Afterwards a
  screenshot-diff report against the last full run (`reports\full-<sha>\`), whose baseline it then replaces.
- **Cameras:** each change commits `world-builder/cameras/<issue>-<slug>.json` with it (format in
  `unreal/Scripts/cameras.py`: world cm, or BNG with a height over the drawn ground or AOD, and a target or a
  bearing). The next check of any tier shoots every camera of each file not yet shot in its present form: befores on
  the world level as last verified, afters on the new one, pairs with a diff % and a stub captions.txt
  (`pairs\<stem>-<sha>\`). Each camera is placed on build/ as it is when the check starts and sight-tested on the
  meshes (eye in a crown, an ellipsoid from its prototype; eye under a roof; the line to its target); a blocked one
  is swung round its target.
- **One editor run, started before the pipeline:** `check_plan.py prestart` names the befores and the reusable
  imports; the editor shoots the befores, imports each region as the pipeline finishes it (`ready\<region>`), and
  goes on when the plan is made (`go.json`, or called off with a reason).
Why:
- The time (#103): pipeline 10 min (town-centre alone 9.5); import and verify 9-16; 132 shots at 7.4 s (16 min); walks
  17; befores and afters in runs of their own. A batch touches every region, so `-Changed` was nearly full. The
  region levels, their 94 shots and their walks are most of what a quick check drops; importing while the pipeline
  builds hides most of the import behind town-centre's build.
- A pixel counts as changed past 24/255 in a channel, a view past 0.5 % of pixels: c309a4b and 316b726's unchanged
  street views differ in at most 0.02 % of pixels at 24, aerials (foliage) in up to 0.36 %.
Rejected:
- Region-level shots in the quick tier: the world level shows the same places, with the seams.
- Quick verdicts recorded as full or changed: a quick run walks nothing, so carried walks would be vouched for by it.
- Cameras chosen per check by hand (`afters1x.ps1`, `pending-scripts\`): each batch needed a script; and given cameras
  landed in a crown or a house several times (lessons 2026-12-09).
- A camera's height read on the new build: a before shot from it could stand inside ground the change cut away.
- pick_cameras.py's crown cylinders (from a tenth of the height, 1 m wider) for the sight test: on #89's cameras it
  flagged two clear eyes; the prototypes' ellipsoids flag neither, and still find an eye in a crown.
Consequences:
- STATE's "Unreal check" says per run its tier: quick-verified (and on what), or full.
- A camera file pushed after a check already covered its change pairs two afters; its pairs show ~0 % diff.
- A failed run keeps the befores it shot (`cameras\<stem>\before\`, spec.json with the file's sha1): the level they
  were shot on is gone, so the next run uses them rather than shooting the changed level.
- A quick run does not clean up old import folders (region levels still use them); the next full run does.
- UNVERIFIED in Unreal until the first run of each tier.
Revisit: when the quick tier's real time is known (target 15-20 min), and with World Partition (M5).

## D90: Meshes import with full-precision UVs; region-wide meshes build no distance field
2026-12-09. #102. `vuckfield_ue._prepare_mesh` sets LOD0's `use_full_precision_u_vs`, and for the meshes D36 keeps
out of distance-field lighting (terrain, roads, buildings, water wider than 100 m; the surround)
`distance_field_resolution_scale` 0, in the one rebuild that also turns Nanite off (`set_nanite_settings` without
applying, then `set_lod_build_settings`). The map check reads both back. The surround's UVs run from the world origin.
Why: Interchange stores UVs as float16 by default: region UVs reach ~800 tiles, where float16 steps by half a tile
(paving joints up to 45 cm off, measured on all 10 regions), and the surround's 94,000 tiles were past its range (one
flat colour). The wide meshes' distance fields were never used (D36) yet built up to three times per import (e72882f's
log: 579 field builds, 1,414 s of worker time).
Rejected: Interchange pipeline settings at import (no Nanite build, full UVs from the start): it would also replace the
glTF material pipeline's stack, untested; float16 with UVs rebased per mesh: still half a tile at 800.
Consequences: 4 more bytes per vertex. The next check is full (unreal/ changed) and re-imports everything.

## D91: The houses of a semi or a terrace share one gable, where the LIDAR lets them
2026-12-09. #96. Follows D60 (one material) with one roof surface. Each house was fitted to the LIDAR on its own
(`roofs.fit_roof`), so two that share a roof stood apart at their party wall. Fitted alone, of the 2,055 party walls
between houses `meshes.roof_pairs` groups, 7 met within 1 cm all along the wall. Ridges stood a median 8.7 cm apart
in height, ridge lines up to 0.75 m apart across, and slopes at different pitches. Now `meshes.shared_roofs` runs
after fitting.

Which pairs. A pair roof_pairs groups is shared, with every pair it chains to, where all of these hold:
- both houses show a gable at the wall (`roofs.gable`): a gabled wing, a roof drawn as one gable, or two lean-tos
  meeting at a ridge. It must be on top over at least half the wall (`meshes.party_wall` reads each house's roof on its
  own outline every 0.25 m);
- the ridge crosses the wall at more than 60 degrees;
- the two ridges run within `SHARED_TURN_DEG` (3 degrees) of each other;
- the roofs stand less than `SHARED_STEP_M` (0.3 m) apart: the ridges' heights, and the mean difference along the
  wall;
- the ridge lines are less than `SHARED_ACROSS_M` (0.75 m) apart across. Further is a staggered row.

The fit (`roofs.shared_gable`). One ridge line at one height, one slope each side, fitted on the houses' LIDAR
together. It uses fit_ridge's limits, on a 0.05 m grid, with each house's heights over its own ground made absolute.
- One pitch both sides, unless each its own fits plainly better (fit_roof's RIDGE_GAIN and RIDGE_MIN_GAIN_M). A free
  ridge keeps fit_ridge's 2.5 m eave floor.
- Each house's ridge is placed on the shared line at its party walls.
- A house whose roof was one plain gable stays one gabled wing when the pitch is one, its box widened to centre the
  shared ridge. Its long walls keep their bays and door. Its eaves there now differ by twice the ridge's offset times
  the slope, and its gable ends are cut at the shared ridge, so their bays, and a door on one, follow it (#105).
- Otherwise the gable is drawn as two lean-tos meeting at the ridge (#31). A complex roof keeps its other wings.

The gate. A chain is refused if any of its houses would then:
- fit its LIDAR worse by more than `SHARED_WORSE_M` (0.05 m rms, `roofs.drawn_rms`, roof_report's measure);
- move a complex roof's gable by more than `SHARED_MOVE_M` (0.15 m) anywhere across its box (`roofs.gable_moved`).
  Its other wings were fitted to meet the gable where it stood;
- stand more than `SHARED_WALL_M` (0.05 m) further apart than fitted alone anywhere along a party wall with a house
  sharing its roof. That covers a neighbour left out of the chain, and one in it whose other wings meet the wall;
- draw a complex roof's ridges and hips (the lines its caps cover, #95) more than `SHARED_CREASE_M` (0.3 m) longer
  (`roofs.crease_length`): a new crease where the gable now meets another wing.
A refused chain is split at that house's pair that stood furthest apart, and each part is tried again. A real step
stays: a bungalow against a house, a terrace stepping down a slope.

Also:
- Materials and wall kinds are still chosen on the roofs as fitted alone (D60, D76), because sharing moves a house's
  heights over its own ground, which their grouping reads.
- Houses across a seam are matched by both regions from the same inputs (#69).
- Manifest `counts.roof_shared`: chains, houses, refusals and why; and over every party wall of houses grouped as
  fitted alone (`meshes.wall_steps`), those meeting within 1 cm and within 10 cm all along it, alone and drawn, and
  those standing further apart drawn by more than 2 and 5 cm. `roof_wings` counts wings as drawn: a shared complex
  roof's gable is two lean-tos, one wing more.
- `tools/roof_report.py fit` shares as the build does within a region (the build also matches the houses across a
  seam); `--alone` does not share.

Why: the steps showed on most semis, and roof courses could not line up across the halves (#96).

Rejected:
- **Setting each house's eave and ridge to the group's, shapes kept** (the issue's second option). Of the 1,345 pairs
  that would qualify, half had ridge lines more than 0.1 m apart across, and 30 % more than 0.25 m. Their slopes would
  still cross.
- **"Apart" judged by the eaves at the wall's ends:** 49 % of gable pairs qualified against 76 %. At 43 % of pairs the
  ends differ in opposite directions (ridge lines apart, pitches different), which is no step of one roof over the
  other.
- **No test of ridge lines across:** a staggered row (harlands 711624908, set back 2.4 m) was fitted as one, and
  refused only by rms.
- **Each house's ridge through its box's middle:** frames 0.47 degrees apart left 8 cm at a terrace's walls. Placed at
  its party walls, the simple pairs left over 1 cm in a chain went from 48 to 17.
- **Always a free ridge, always two lean-tos** (the first build; review FAIL):
  - 104 of 751 plain gables got eaves more than 0.5 m apart;
  - doors moved on 8 % of shared houses. A plain gable drawn as two lean-tos is cut into other wall pieces.
- **No limit on a complex roof's gable:**
  - 209 complex roofs' gables moved by a median 0.37 m;
  - 10 newly hid a wing (#61) and 3 newly stood a wing's end 0.3 m or more on it (#70), none of these moving less than
    0.27 m;
  - new-town 454072612's eave dropped 1.15 m under its hipped wing.
- **No test of the walls outside a chain** (review FAIL): 51 party walls stood more than 10 cm further apart. A chain
  split by a test left a house on its neighbour's slopes, away from the one it had met (14 and 16 Campbell Close,
  ringles-cross: 0.07 -> 0.51 m).
- **Materials on the shared roofs:** 9 houses changed wall kind, and 64 and 66 New Town fell out of one roof_pairs
  group.
- **No test of new creases** (second review): within the 0.15 m move limit, 3 complex roofs drew new ridge or hip
  lines. Town-centre 460624243's hip ridge stood 5.6 cm over the shared gable (0.8 cm alone), and 8.5 m of new caps
  crossed its slopes. New-town 483697017 gained 2.9 m of caps. Town-centre 482736646 gained 0.9 m, and edges shared by
  4 and 6 faces.

Consequences (ten regions, the full build of this change against its own roofs fitted alone; counts against main's
build at e72882f; `scratchpad\b13\`: m13.py, e13.py, ties3613.py, cx13.py, seam13.py on the build's captures):
- **Party walls** of houses sharing a roof, 2,055 in all:
  - meeting within 1 cm all along: 7 -> 890;
  - within 10 cm: 236 -> 955;
  - median step 0.39 -> 0.19 m;
  - further apart by more than 2 cm: 26; by more than 5 cm: 0;
  - between two shared houses (923), 95.8 % meet within 1 cm.
- **Houses:** 1,623 (1,660 with the houses across seams) in 729 chains. 391 chains were refused before splitting: rms
  198, moved 109, walls 147, creases 40, no shared ridge 1 (a chain may fail on several).
- **Roofs** that change, 1,623: 670 plain gables widened, 909 free ridges alone, 44 complex:
  - rms against the LIDAR (roof_report's measure) mean +0.007 m, worst +0.049 m (harlands 507090638), 3 better by
    more than 0.1 m; the sample-weighted mean rms per region up by at most 0.002 m;
  - a widened house's eaves at its front and back walls stand a median 0.10 m apart (equal alone); 56 more than 0.3 m,
    10 more than 0.5 m, worst 0.76 m (town-centre 460094936). Where its eave moves, its rows of windows can change
    (13 plain houses in the second review, e.g. harlands 454072663);
  - no changed complex roof draws a new crease, area twice or crack (roof_report defects' measures, cx13.py);
  - `--alone` fits are byte-identical to main's code; ledged roofs, roofs hiding a wing, steps over 0.3 m and complex
    roofs as before (roof_report, second review).
- **Unchanged:** wall kinds and roof materials (chosen on the roofs alone; roof_pairs and wall_pairs as on e72882f), and
  front doors 6,181.
- **Doors:** 36 shared houses' doors move, 0.2 to 6 m along their wall, 27 of them by more than 2 m; 5 gain or lose a
  step. The door point is the same; the bay it is drawn in moves:
  - 20 were on a tie in their roof's layout alone: 19 within 1 cm of the ridge's split of a gable end, 1 at a bay
    boundary (#105);
  - 16 were not (15 free ridges, 1 plain gable): the shared ridge moved the gable end's split, by up to 0.55 m, and
    the bays on its two pieces were laid out again. #105 now asks for a door placed along the whole wall, where a
    split does not move it.
- **Seams:** the 57 houses two regions both match come out the same in both (37 shared in both).
- **Left:**
  - A terrace's houses out of parallel by up to 3 degrees can stand up to a few cm apart at their walls
    (ringles-cross 441976319/441976336: 8 cm). Complex roofs' other wings still meet the party wall unmatched.
  - Roof courses (D87) start at each house's own wing eave, so they still miss across a shared party wall (within a
    tenth of a course on 48 % of level walls with the same tiles, second review); on a widened wing the slope nearer
    the ridge starts mid-course at its drawn eave (#106, textures).
- Blender pairs (`previews\b96\after\pairs\`, 8 cameras in `world-builder/cameras/96-semi-heights.json`, whose houses
  are drawn the same now): the step at each party wall is gone. UNVERIFIED in Unreal.

## D92: The ground is one grass texture with nothing in it to repeat, tinted per vertex by land cover, canopy and noise; every glb's UVs are kept near 0
2026-12-09 (textures lane, ground batch; batch 4 of D70). All open ground (every region's terrain and the surround) is
ambientCG Grass004, flattened, tinted per vertex (glTF COLOR_0, which multiplies the base colour) by OSM land cover,
the LIDAR canopy and BNG noise; the regions fade into the surround's countryside at the world's outer edge; and the
glb stores every piece's UVs shifted by whole repeats to near 0.

**Before.**
- All open ground was one procedural 256 px tile, 6 m a repeat. Its 1.5 m blotches showed as a grid from the air.
- Terrain UVs were region-local metres, so the tile jumped at seams. No land use reached the ground.
- Every import had Interchange's `bUseFullPrecisionUVs: false` (read from the .uasset). The surround's UVs, BNG metres
  (94,000 repeats, past float16's 65,504), drew one flat colour in Unreal: the "smoother grass" meeting the regions in
  a straight line (Blender, float32, drew it tiled). D90 now imports at full precision.

**UVs** (`textures.compact_uv`, applied by `build._export` to what the glb stores; the meshes keep theirs):
- each connected piece is shifted by the whole number of repeats nearest its centre, per axis, where any of its UVs
  lies past SMALL_UV (8) repeats;
- never along an axis that does not repeat (ONE_TILE), nor on facades, shopfronts, doors and foliage; by an even
  number along a mirrored axis (MIRROR_V). A repeating texture looks the same (reviewer: every material's stored UVs
  match main's build modulo whole repeats);
- terrain UVs are BNG metres before that, so seams agree; the surround's run from the world origin at whole tiles,
  its outer ring's grass 4 times larger (`Ring.uv_scale`: at 1.4 m its UVs reach 11,900, past the contract's 8,192;
  past 5 km only the mean shows).

**Texture.** ambientCG Grass004 (CC0), 1.4 m a repeat, 1K, with normal and ORM maps.
- Procedural (Substance), not a photograph: neither library has a CC0 photograph of a green lawn; Poly Haven's
  grass sets are brown or autumn.
- Flattened (`photos.Kind.flatten_m`, 0.12 m): variation wider than about a quarter metre goes from every map.
- A third of its occlusion kept: all of it (mean 0.81) darkened every shaded ground by a fifth.
- Its mean GRASS_MEAN (111, 118, 66) is at least every tint's in each channel (a vertex colour is at most 1).

**Colour** (`ground.py`, a function of BNG position; sRGB):
- land cover from the raw OSM, the region's own download and its neighbours' (town-centre's lacks the members of two
  wood multipolygons west-park's has): woods' floor (104, 88, 62), scrub (70, 86, 48), meadows and farmland
  (94, 112, 56), lawn (80, 112, 54) in the town (urban land use, parks, playing fields, schools, churchyards, and
  within 30 m of any building, multipolygons included); countryside elsewhere: lawn-green pasture to meadow in
  field-sized patches (260-700 m), as the surround;
- the LIDAR canopy (first return 2.5 m over the ground, off buildings, as trees.py): a mapped wood is leaf litter
  under its canopy and rough grass (scrub) in its clearings; dense canopy past the town is woodland floor; ground
  under a full crown 12 % darker (woods' floor there about (98, 83, 58));
- noise: brightness +-10 % (7, 22 and 80 m); drier patches, up to 25 % towards (112, 112, 62), at 30-110 m, not in
  woods;
- at the world's outer edge (not a seam) the last 30 m blend into the countryside with no noise under 50 m: what the
  surround's finest ring (25 m cells) can draw;
- rasterised on the 2 m BNG grid the terrain's vertices lie on, softened (sigma 2.5 m; canopy 3 and 8 m).

**Surround.** The same material and countryside; its rings drop noise shorter than two cells; on the regions'
outline the finest ring takes their edge colours (averaged as its triangles spread them), its skirts theirs; each
coarser ring the finer one's.

Why: the coordinator's ground batch. The defects were the grid from the air and the line at the world's edge.
Rejected:
- a material graph with world-aligned UVs and a macro texture: an `unreal/` change, where COLOR_0 needs none;
- the terrain split into a material per cover (a leaf-litter texture): the town lane's tests read terrain.glb's grid
  in vertex order, and the boundaries would follow 2 m cells. Later, with town's say;
- lawn for all unmapped ground: the regions' rural edges met the surround in a line;
- woods' floor wherever OSM maps a wood: Views Wood's clearing read as sunlit dirt;
- all unmapped dense canopy as woodland: garden trees and unmapped sheds made brown blotches in lawns;
- Grass007 (weeds, twigs that would repeat every 1.4 m).

Consequences (10 regions, the final build):
- Seams: all 19 draw identical vertex colours (one vertex 1 unit apart, new-barn-lane|nursery-lane) and texture
  positions (1/30,000 of a repeat). The reviewer's first pass found town-centre|west-park 83 units apart (a
  multipolygon one download lacked), fixed by reading neighbours' downloads.
- The world's outer edge, region vs the surround's finest ring at 6,750 edge vertices: mean 0.7, p95 2.5, max 6 units
  per channel (before the edge blend: mean 7, p95 27, max 81). Its cost: the fade covers edge woods too, 6 ha of
  woodland floor under their trees turned pasture (ringles-cross, west-park, ridgewood); seam ends fade alike on both
  sides. Ring 1's skirt UVs reach 7,714 of the contract's 8,192 (a world about 670 m wider needs its uv_scale too).
- Reviews: the reviewer FAILed the first build (the seam step, the edge step, multipolygon buildings missing from the
  garden and canopy masks, two tests), then PASS-with-notes on this one (the Meads Medical Centre and the hospital
  now lawn with no canopy on their roofs; read_ways unchanged on all 11 downloads; full pytest 1214 passed).
- Cover of the drawn ground (802 ha): lawn 462 ha (the town's and the countryside's pasture), woods' floor 156,
  meadow 154, scrub 32.
- float16 UV error after compact_uv, worst per material (only if an import fell back to 16 bits): roof tiles and caps
  1 cm (was 27-40), plain walls 2.1 (was 36), paving 22.5 cm and tarmac 25 (connected street networks, as before),
  grass 30 cm on 1.4 m tiles (each region's terrain one piece), the surround a few metres (was overflow). #104
  (platform wall UVs at 224,000 tiles) fixed.
- glb: terrain.glb 112.6 -> 137.8 MB over the 10 regions (COLOR_0, grass maps), all region glbs 439.7 -> 464.8 MB;
  surround.glb 4.5 -> 6.6 MB. A full build about 23 min at below-normal priority.
- UNVERIFIED in Unreal. Blender: `c:\source\vuckfield-textures\previews\ground\final\pairs\` (against main's build,
  `before\`). Unreal befores: `experiments\before-ground-e72882f\`; cameras `world-builder/cameras/ground-batch.json`.
  Colour is judged in Unreal (D71): in Blender the woods' floor under a dense canopy reads near black.

## D93: A driveway has no pavement: paving beside one alone is a path, on its own ground
2026-12-09. #90. Paving within KERB_REACH_M (3 m) of a carriageway is a pavement (`streets.pavements`): levelled with
the street (D66), graded behind (D58, D61) and capped at its kerb (D52). A driveway (`service=driveway`: one
property's way in) no longer counts unless it has a pavement of its own (`streets.kerbed`): a band, by its tags or its
class (The Nightingales, harlands 548190/120045, is a residential road also tagged service=driveway), or a sidewalk
OSM maps as its own way. The kerbs are `Streets.kerbed_near`: the carriageway less what only driveways cover, taken
KERBED_SLIVER_M (1 cm) wider so the merged carriageway leaves no slivers along a driveway's edge. At a driveway's
mouth the road's own edge and its rounded corners stay kerbs, and so does a road a driveway is mapped along. The
paving mesh caps only paving within KERB_REACH_M of `kerbed_near` (`kerbside_cap`; exactly `_kerb_cap` where every
carriageway is kerbed), so a path uphill of a driveway is not drawn under the grass.

Why: public footpath 440496148 (Uckfield FP 12) runs 2.75 m off driveway 714065396's edge (harlands 548109/119788).
Its near edge lay within 3 m, so the driveway's levelling took the path as the driveway's pavement and raised it
0.55 m. Footway 417724171, leaving it eastwards, then fell 0.98 m in its first 5 m, at up to 1:2: #90's kink, on the
world walk `eastbourne-road-to-old-common-way`. Both now lie on the LIDAR's ground: 0.41 and 0.43 m in any 5 m, the
hillside's own fall. A driveway leads to one house; a path beside it is a public way of its own, not its pavement.

Rejected:
- **Every private way** (`PRIVATE_CLASSES`: estate service roads, yards, parking aisles and tracks too). Measured on
  six regions from the same inputs (main -> this): paths more than 10 deg steeper than the ground 895 -> 824 m^2,
  against 868 for driveways alone. But it took 502 m^2 of paving beside untagged service roads off the pavements,
  among them path 1342907535, which runs 0.3 m from service road 60145736 for 50 m (nursery-lane 547482/119849): a
  pavement in all but its tags, which the service road's levelling should carry. Kerb swinging over 5 cm
  2,170 -> 2,176 m.
- **A gentler ramp for paths near a levelled street** (SHAPE_PATH_SLOPE under 1:2, #90's other option). Here the
  ramp was the symptom: the path should not have been raised. Elsewhere paths still meet levelled streets as before:
  1:1 for grading (#65, the owner's call), 1:2 for shaping (D66).
- **Leaving it.** The world walk passes the kink.

Consequences. Measured on the captured inputs of all ten regions (main a362807's code -> this; scratchpad `s15`
m90.py and sum90.py; the review re-planned each region with the code, `rv90`):
- 143.0 m^2 of paving beside driveways, 19 pieces over 0.05 m^2 (harlands 3, nursery-lane 4, new-town 1,
  town-centre 11), stops being a pavement; most of it is paths that touch a driveway;
- paths more than 10 deg steeper than the ground was (#90's town-wide figure): 1,052.9 -> 1,028.7 m^2 (harlands
  81.3 -> 57.6); paving newly steeper than 1:3 1,116 -> 1,101 m^2, than 1:2 and 1:1 as before;
- paving under the drawn ground 129.1 m^2 as before; kerbs off by more than 0.1 m 663 -> 664 m, swinging over 5 cm
  2,770 -> 2,771 m (the kerb measure still counts a driveway's edge with a path against it); carriageway steepness and
  terrain over 45 deg as before; nothing moves off the world or rises under a building or water.
Built against main's build:
- glbs change only in harlands (roads, terrain), new-town (roads, terrain; one wall's foot by 2 cm), nursery-lane
  (roads, terrain, buildings) and town-centre (roads, terrain); the other six regions are byte-identical;
- the nursery-lane door at 547663.5/119631.3 comes down 0.40 m onto its ground and loses its flight (front_steps
  57 -> 56, front_doors_over_ground 58 -> 57): main had raised the footway and steps beside driveway 457749018 by up
  to 0.8 m, and its sill (D86) with them. No other door or step moves;
- terrain: 108 vertices move more than 1 cm (harlands 56, town-centre 30, new-town 14, nursery-lane 8), lowered by up
  to 0.90 m where main had raised a path with a driveway and raised by up to 0.64 m where main had cut one (harlands
  548124/119818, town-centre 547178/121520, new-town 547398/120196: back to the ground as it was); three trees are
  re-seated on it; no paving lies under the ground anywhere it did not;
- the world walk `eastbourne-road-to-old-common-way` comes down 0.28-0.61 m over six points at the spot.
- Paths beside a driveway now follow the bank round the levelled driveway, at up to SHAPE_PATH_SLOPE (1:2), where main
  had them level with it (raised or cut). For example nursery-lane 547667/119630 is 18-22 deg (ground 7 deg, main
  1 deg), and town-centre 547178/121519 is 27 deg (ground 20 deg). Over all changed faces it is still a net gain:
  paving more than 10 deg steeper than the ground in harlands 27.1 -> 1.5 m^2.
- Seams: every seam vertex is shaped alike on both sides (|dz| 0).

UNVERIFIED in Unreal (cameras: `world-builder/cameras/90-driveway-paths.json`). Revisit if a driveway with a mapped
sidewalk turns up, or if a path beside a parking aisle or service road reads wrong where it is levelled with it.
)

## D108.1: Decisions are numbered by issue, D<issue>.<n>; an index of one line each is kept beside them
2026-12-10. #108. The owner asked for decision IDs that cannot race. D1-D93 stay as they are; every decision after
them is `D<issue>.<n>`: the issue it belongs to, and n counting 1, 2, ... within that issue
(`python world-builder/decisions.py next <issue>` prints the next free one, reading this checkout and origin/main). A
decision with no issue opens one first. `world-builder/memory/decisions-index.md` holds one line per decision (ID,
date, title, what superseded it), generated by `decisions.py index`; check.py fails when it is out of step, on a
duplicate ID, or on a new bare `D<n>`. decisions.md, the index and lessons.md merge with git's `union` driver
(`.gitattributes`), so two lanes appending at once rebase without a conflict.
Why: four lanes took "the next free number" and found it taken at push time; #76's number changed four times across
12 files (lessons 2026-12-08, textures). An issue is worked by one lane, so its decisions are numbered by that lane
alone, and the ID points at the discussion.
Rejected: a reserve script handing out the next number (a lock in the git common dir): race-free on this PC only,
and a reserved number never used leaves a gap that check.py would have to excuse; numbers reserved by pushing a stub
to main: a push mid-work, and stubs left behind.
Consequences: the record-decision skill and CLAUDE.md say so; lane briefs no longer take a number before pushing. A
union merge can leave two index lines in another order: regenerate the index (check.py says so).

## D108.2: Pipeline-changing pushes take turns in a push queue; `build changed` rebuilds only regions whose inputs changed
2026-12-10. #108. The owner asked for a push queue and incremental rebuilds.
- `world-builder/pushq.py` (stdlib): `needs` says whether work not on origin/main touches the pipeline's inputs
  (`pipeline/vuckfield/`, `pipeline/pyproject.toml`, `regions/`, `world.json`); such a push joins the queue, waits
  for its turn, then rebases, rebuilds, tests and pushes, and says `done`. The state lives in the repository's
  common git directory, which every worktree on this PC shares. The holder renews its turn at each step
  (`pushq.py turn`, which also confirms it still holds it); a turn not renewed for 45 min is dropped, and its
  holder's next `turn` exits 4 so it does not push. Docs-only pushes never queue.
- Every build records what it read in `build/regions/<id>/inputs.json` (`vuckfield/inputs.py`), by part: code (the
  files as they stand), packages, its own definition, its neighbours' (within 250 m; every region's floor lines),
  and its data files. `python -m vuckfield build changed [--jobs 3] [--dry-run]` rebuilds the regions whose parts
  differ, saying which part, longest first, each in its own process after the OSM shifts are settled (as
  check_plan.py does), then rejoins the world.
- With `VUCKFIELD_TEST_BUILD=0`, a region whose build differs from its inputs is skipped by the real-data tests
  ("built from other inputs: build changed"), instead of read as current.
Why: a lane that rebases onto another lane's pipeline change must rebuild before its tests mean anything (lessons
2026-12-08, buildings #69: a clean rebase broke every build), and two lanes doing so at once each rebuild twice. The
main checkout's real-data tests failed on a build two days old that nothing marked stale.
Rejected: the coordinator granting turns by message: lanes cannot message it mid-run, and a lock is minutes faster;
rebuilding per output (terrain only, say): every module feeds every region's build, so the region is the unit;
file times for staleness (the contract test's): a rebase rewrites files whose content is what the build read.
Consequences: any code change still rebuilds every region; a docs-only rebase rebuilds nothing; a new region
rebuilds itself and the regions within 250 m. check_plan.py's pipeline step could read the same records (unreal
lane's call).

## D108.3: STATE.md keeps the present only: the Unreal check's history is a log of its own, owner questions are issues
2026-12-10. #108. The owner asked for STATE.md to be restructured.
- `world-builder/memory/unreal-checks.md`: every run of build_headless.ps1, newest first, with its tier, minutes by
  phase, what it paired and the pair folders. STATE.md's "Unreal check" keeps the last run and what main is
  verified up to. The unreal lane writes both.
- Every question for the owner is a GitHub issue labelled `owner-ask` (and its lane's label, where one lane owns it): the question, where
  to look (pair folders and shots), and what each answer does. STATE.md's "Owner asks" lists them by number in a
  few lines. The owner answers in a comment or to the coordinator; the lane acts and closes the issue. Opened on
  2026-12-10: #109-#120; labelled: #13, #22, #42, #54, #62, #99.
- check.py: STATE.md at most 70 lines (was 100).
Why: STATE.md had reached 98 of its 100 lines, 45 of them owner questions and pair folders going back to 2026-12-07;
every session reads it at start, and answers to questions had nowhere to land but a lane's next session.
Rejected: a separate owner-asks.md: one more file every lane edits at once; issues number themselves, notify the
owner and hold the answer next to the question.
Consequences: lanes open an owner-ask issue instead of adding a STATE line; the handoff skill says so.

## D108.4: A coordinator runs the lanes as agents; every session refines the process as it goes; lessons by lane
2026-12-10. #108. The owner's process changes of 2026-12-10.
- The coordinator is a session on the main checkout (skill `coordinate`): it briefs and spawns the four lanes as
  background agents (`.claude/agents/{town,buildings,textures,unreal}-lane.md`: what each owns, what has cost it
  before, and one common block of rules), relays between them, calls the unreal lane's checks (`-Quick` per batch,
  `-Full` daily), keeps a process log and pauses with a retro (`world-builder/memory/retros.md`). Lanes stop and
  report in one shape (STATUS / PUSHED / NEEDS / SLOWED / LESSONS / NEXT).
- Continuous refinement (CLAUDE.md): a lesson is written when it costs time, not at the handoff; every report and
  handoff says what slowed it, with numbers; at each pause a lesson seen twice is promoted into CLAUDE.md, a skill,
  an agent or a check, and superseded ones are pruned.
- lessons.md is grouped: Promoted (11 recurring lessons and where each is now enforced), Process, Town, Buildings,
  Textures, Unreal; 2 superseded lessons pruned (named in it).
- The reviewer agent mutates every new test, compares the change's build with a baseline build, and reviews from the
  point of view of a lane whose files or surfaces the change touches. The handoff skill records camera files and
  QUICK-VERIFIED vs PASS, and starts with "what slowed me".
- check.py fails on control characters in the framework's text files (lessons, Promoted 4: five times by now).
- A session hands off after a pushed item once it has run 2-3 hours.
Why: the coordinator's procedure lived only in a pasted prompt, and lane briefs were rewritten by hand each session;
the same lessons recurred across lanes (measure what is drawn: six times; backslashes eaten: five) because nothing
moved them from a date-ordered list into the places sessions read.
Rejected: a lane agent per role inside a lane (a town reviewer, a town builder): framework growth is earned, and the
reviewer already serves every lane; one long lessons file in date order with tags: nobody reads 411 lines.
Consequences: new agent files became spawnable types within the session that wrote them (2026-12-10, minutes
later); where a type is missing, spawn `general-purpose` with the agent file's text. Revisit the push queue and the
report shape at the next retro, with its numbers.

## D108.5: A build's record also holds the environment it ran in, and the data as it found it
2026-12-10. #108. Refines D108.2 after its review (round 1 FAIL), before its code reached main.
- A part `env`: the environment variables that change what a build draws (`inputs.ENV`: VUCKFIELD_PHOTOS, default
  1). A test fails on any other `VUCKFIELD_*` read in the pipeline (VUCKFIELD_OFFLINE is exempt: it decides only
  whether missing data is fetched, and the data part sees what was there).
- The data part is the cache as the build found it when it started (`inputs.snapshot`), plus only the files absent
  then and present at the end (its own downloads). A file another process replaced meanwhile keeps its old entry, so
  the next `build changed` rebuilds.
- `pillow` is a declared dependency (photos.py and textures.py import it; it came only through matplotlib, a dev
  extra), so the packages part sees its version. The neighbours part says whether the region is in the world.
- With building on, pytest names stale regions in its report header; with VUCKFIELD_TEST_BUILD=0 they are skipped.
Why: the reviewer showed a photos-off build reading "as built" (`textures.sources()` procedural against
ambientcg), and 19 of 26 mutants of inputs.py surviving its tests. The tests now change each kind of input in a
temporary world and expect exactly its part to change: 31 of 31 mutants killed.
Rejected: recording every environment variable (paths and user names differ between lanes and would mark every
copied build stale); hashing the data files' contents (the 2.1 GB cache read for every check).
Consequences: records made before this lack `env` and read as stale once: rebuild (or copy a fresh build).

## D122.1: An Unreal check's pipeline step rebuilds what the pipeline's own records call stale
2026-12-10. #122. Follows D108.2 (every build records what it read; `build changed`).
- `check_plan.py pipeline` (run by `build_headless.ps1` in every check) asks `vuckfield.inputs.stale(r)` for each
  region, in the venv it runs with (it stays stdlib-only), and rebuilds the stale ones; `--force` and `--missing` are
  as they were. The order is `build changed`'s: longest expected first (`cli.expected_seconds`: the last build's
  seconds, else guessed from the area, so town-centre still starts in the first round after the records began).
- Kept: every OSM shift settled first, alone; the `ready\<id>` markers the editor imports from; a failed build retried
  alone; `build_headless.ps1` joins the world again after, every run.
- Gone: its own all-or-nothing fingerprint (`pipeline_inputs.json`: the git trees of pipeline/vuckfield,
  pyproject.toml, regions/ and world.json, the whole cache, the venv's packages) and the outputs record kept with it.
Why: one notion of stale, not two; a push that adds or edits one region's definition (M5 adds them one at a time),
changes cli.py alone, or refreshes one region's data rebuilt all ten regions in the next check (10.8-15.6 min), where
the region and its neighbours within 250 m do. Uncommitted edits are hashed as they stand, so a dirty tree no longer
forces a full rebuild that is never recorded.
Rejected: parsing `build changed --dry-run`'s text (a format for people); importing vuckfield into check_plan (it
would stop being stdlib-only and import the pipeline into every planner call).
Consequences: what Unreal re-checks is still decided by the plan step's own per-region fingerprints (what the
importer loads), a different question. The first check after D108.2 rebuilds every region once (no records yet).
The old step also rebuilt a region whose build/ files had changed with no input changing (its outputs record); that
is gone, as in `build changed`: a build interrupted on unchanged inputs (a forced rebuild stopped half way) would leave
its old inputs.json and read current. A build that dropped its record when it began would close that (D108.2's code).
--force and --missing build without the records if they cannot be read; a check (neither) stops instead.

## D121.1: A check's shot settles 0.5 s after the move and 0.5 s after the loads (each at least 50 frames), and waits for its PNG, not a second
2026-12-10. #121. Replaces the 2 s + 4 s settle and the fixed 1 s wait for the PNG in `automation._take`.
- `_take`: move; `_settle(0.5 s, 50 frames)`; `finish_loading_before_screenshot`; `_settle(0.5 s, 50 frames)`; shoot;
  then poll until the PNG ends in its IEND chunk (`png_complete`), not a fixed second. A settle is whichever comes
  later, its seconds or its frames (polled once a frame), so a run that renders slower still gets its frames.
- Measured on 351174a's world level, in two experiment runs (`experiment.ps1 -Sweep` and `-Passes`, both new):
  - settle-121: 9 world views, each shot after a cut from the view a check shoots before it, at settles of 6, 2.5, 1.5,
    1, 0.5 and 0.2 s between two 12 s references. Every settle matched a reference within 0.13 % of pixels (the
    references matched each other within the same); the light at two views drifted over the 90 s spent there (mean
    luma 1.3 and 1.8), every settle alike, so `settle_report.py` judges a shot against the nearer reference.
  - passes-121: all 38 world viewpoints in order, cold (the first visit, as a check sees them) at 0.5 + 0.5 s, then
    at 2 + 4 s; against 351174a's quick run (another editor session, 2 + 4 s; 37 of its 38 shots: nevill-road was
    carried over from 2fedd7e): median 0.00 %, max 0.04 % of pixels (0.08 % with nevill-road), mean luma within
    0.12. A shot took 1.37 s at 0.5 + 0.5 s and 6.36 s at 2 + 4 s (7.3-7.4 s in the checks, with the 1 s PNG wait;
    the PNG is complete 0.04 s after the task, the task itself takes 0.49 s). The move's 0.5 s saw 40-42 frames
    (~80 a second; the load's 56-61), so in a check the move settle runs on its 50-frame floor and a shot takes about
    1.45-1.5 s.
Why: the shots were the largest phase of a full check (16.7 of 60.9 min); 7.0 of each shot's 7.4 s were waits.
Saves about 5.8 s a shot: about 15 min of a full (132 viewpoints and 26 afters after the pipeline) and about 4 min of
a quick (about 41 shots).
Not measured: the region levels (94 viewpoints, 56 seen only there: every town-centre and nursery-lane view, and the
ten overviews looking down 29-59 degrees) and the befores shot while the pipeline builds beside them. The frame floors
cover per-frame accumulation under load; `finish_loading_before_screenshot` covers streaming; auto-exposure adapts
by time, and no measured cut changed the light much. Revert trigger: if the first full flags region-level views of a
region whose build has not changed since 2fedd7e (not harlands, new-town, nursery-lane, town-centre) at over 0.1 %
against baseline-full, run `experiment.ps1 -Level town-centre -Passes "0.5:0.5","2:4"` and go back to 2 + 4 s for the
region levels if its cold pass differs from its 2 + 4 s pass by over 0.1 % of a view.
Rejected: 0.2 s (enough on warm views, untested cold); a settle by frames alone (seconds keep it readable, and at the
load's ~120 a second they agree); reading the viewport's pixels until they stop changing (a capture per frame costs
more than the settle).
Consequences: the first full after it re-shoots the baseline at the new settle. Shots in a check are deterministic
across sessions on one level (<= 0.04 % on the same build): the 0.6-0.9 % that #103 calibrated THRESHOLD_PCT on,
between 2fedd7e and 351174a, were the builds' differences, not render noise (#128).

## D121.2: The region levels keep the 2 + 4 s settle; the world level and the cameras keep 0.5 + 0.5 s
2026-12-10. #121. Amends D121.1 by its own revert trigger, before any check ran it.
- `automation.REGION_SETTLE = ((2.0, 0), (4.0, 0))`: `_screenshots` (every region level's viewpoints) settles 2 s after
  the move and 4 s after the loads, as before #121; the world level's viewpoints and the committed cameras' befores and
  afters keep D121.1's 0.5 + 0.5 s (50 frames each). Every shot still waits for its whole PNG, not a second.
- Measured (experiment passes-121-town-centre, the coordinator's slot, 2026-12-10 12:5x): town-centre's 11
  viewpoints, cold at 0.5 + 0.5 s, then at 2 + 4 s, in one session: median 0.005 %, max 0.127 % of pixels; two views
  over D121.1's 0.1 %: bridge-side 0.13 %, river-uck 0.11 % (mean luma -0.40). Both look at the river: their 2 + 4 s
  shots differ from 2fedd7e's 2 + 4 s shots by 0.11 % and 0.14 % too, and river-uck's mean luma reads 91.35 at 0.5 +
  0.5 s, 91.76 and 91.22 at 2 + 4 s in two sessions. So the water varies by about as much whatever the settle; but
  the trigger was set as a plain 0.1 %, the coordinator asked for it to be kept, and the region levels are where it
  fired.
Why: a full check is not where a settle should be learned; the conservative half costs ~8 min of a full, not the
change. Saves: 64 world and camera shots x ~5.8 s + 94 region shots x ~0.8 s (the PNG wait): about 7.5 min of a full
(was ~15 with D121.1 whole); a quick (world level only) still saves about 4 min.
Rejected: keeping 0.5 + 0.5 s everywhere on the reading that the river's own noise set the trigger off (the trigger
should have compared against each view's own noise, but it did not, and nothing after the fact should rewrite it);
reverting everything (the world level and cameras were measured at 38 + 11 views without a view over 0.04 % on one
build, apart from these river views).
Consequences: to bring the region levels to 0.5 + 0.5 s, measure each view's own noise first (two 2 + 4 s passes in
one session), then compare the cold 0.5 + 0.5 s pass against that, per view (#121).
## D32.1: Budletts' two sunken lanes go onto their floors; two stretches of one road at most 12 m apart are one
2026-12-10. #32 (region 11, budletts), D77 and D78 applied. `tools/road_floors.py budletts` proposed three stretches;
budletts keeps two lines (`road_floors`):
- **A272, Budletts Lane** (4119253, and London Road 8134753 to the roundabout; primary, 60 mph, drawn 7.5 m), 247 m
  from 547155/123480 to 547399/123485: a floor 4.5 m wide at the tool's 0.15 m tolerance (5.5-7.5 m within 0.5 m),
  between banks 2.3/2.1 m (1.5-3.5 m), under a continuous canopy, rising smoothly at 2.6 %; OSM draws the road 3.6 m
  north of it (up to 4.9 m), on the north bank's slope, its far edge 2.4 m up the bank (up to 3.3).
- **Millwood Lane** (92720337; residential, 30 mph, drawn 5.5 m), 143 m from 547345/123725 to 547453/123632: a floor
  4.2 m wide (5-9 m within 0.5 m), banks 1.1/1.4 m (up to 2.8); drawn 4.0 m off it (up to 4.8), its far edge 1.0 m up
  (up to 2.4). Its holloway runs 547367-547415; the rest of the line is its tapers, over flat ground.
Neither floor leaves room for a pavement (D78), so neither road has one along its line (OSM tags no sidewalk on either;
a 60 mph A road in a holloway has none).

The tool proposed the A272 as two stretches, 211 m and 56 m, their lines overlapping by 20 m: at 547348-547352 the
holloway's bottom narrows to a V 1.5-2.5 m wide, the floor's centre reads 1 m off the drawn road there, and both
stretches end naturally at that one section. `road_floors.py` now makes two stretches of one road on the same side at
most MAX_MISS_M (12 m, the lost floor one stretch carries across) apart one (`_merged`): the natural ends between them
are dropped and the offset bridged, so the line stays on the floor (2.0-2.4 m off the drawn road there). Two left apart
whose lines would still overlap (further apart, or on opposite sides of the road) are flagged (`_overlap_m`), to be
decided together. It changes no other proposal in the world (all eleven regions re-run; the kept lines identical, the
review's run too) and flags none.
Why: the A272's and Millwood Lane's floors are plain for 50-250 m, both banks over 1-2 m, with the roads drawn 3.5-5 m
off them up the bank: D77's case. Kept as proposed, the A272's second line would pull the road back onto its drawn line
inside the first's taper and out again: from 2.4 to 0.1 m off within about 4 m.
Rejected:
- the two A272 lines as proposed (the kink above); the first alone (leaves 56 m drawn 1.6-2 m off the floor);
- merging wherever the two lines would overlap (the first version): it bridged up to 60-80 m, overriding MAX_MISS_M,
  and held a road 3.6-3.9 m off its drawn line across open ground, or up the bank where the road was back on its floor
  (review rv32);
- leaving the A272 as drawn: its carriageway covered 59 % of the floor line, up to 1.17 m over the floor;
- a narrower A272 to fit the floor: road widths by class are shared by every region (`meshes.ROAD_WIDTH_M`).
Consequences (budletts built without and with the lines, the same code; `scratchpad\town16` mfl.py, tmoved.py,
glbdiff.py; the review's `scratchpad\rv32`):
- carriageway on the A272's floor line: drawn at 59 % -> 100 % of it, over the floor median 0.24 -> 0.07 m, max 1.17 ->
  0.34 m (over the V's bottom; 0.18 where the floor is at least 3 m wide); Millwood Lane 4 % -> 100 %, max 0.20 m;
- carriageway over 15 deg 108.8 -> 92.1 m^2 (over 25 deg 5.7, unchanged). The A272's north edge still stands about
  0.4 m up the bank at 547275-547305 (up to 20 deg), where the floor is 1.75-3 m wide;
- paving drawn 18,566 -> 17,047 m^2: 1,519 m^2 of default bands beside the two roads, 872 of it inside the no-room
  strips; paving over 1:3 256.5 -> 253.0 m^2; paving under the ground 8.9 m^2 before and after;
- terrain moves only along the two lines (1,952 vertices in 41 clusters, -2.0 to +2.1 m, all within 14 m of a line).
  The north banks the drawn roads had cut come back up towards the LIDAR's, the floors are lowered, and the banks
  beside the carriageway are cut back: the 7.5 m A272 lies on a 4.5 m floor and the ground is still shaped for the
  pavement bands not drawn (D78), so a shelf of 2-3 m at road level runs beside it and the holloway reads wider at
  road level. Ground within 12 m of the line more than 1 m under the LIDAR: A272 864 -> 1,460 m^2 (5.9 m^2 a metre,
  the most of any kept line, against 2.0-5.4), its south bank, intact before, cut up to 2.0 m (547237/123474: 2.4 m
  over the floor -> 0.4 m); Millwood Lane 72 -> 204 m^2. A look for the owner;
- one building is refitted, the Willows Sawmill's shed 653257524 (its floor +0.42 m). Its door, on the lane side,
  rises 37.89 -> 38.39 m (the LIDAR's ground there is 38.6) and its one-block step becomes a flight of 7 (0.94 m) down
  to the ground in front, graded 0.6-1.0 m under the LIDAR by the lane's shaping. Along that wall the ground saw-tooths:
  the grid vertices 0.1-0.5 m from it are held near the LIDAR (38.00-38.92) while their neighbours 1.5-2 m out are cut
  to 37.24-37.32 for the band not drawn, steps of up to 1.32 m between neighbours (0.48 m before), a jagged line at
  the brick base (`previews\b32\after\pairs\sawmill-shed-door.jpg`). A look for the owner, with the shelf above.
  The manifest's counts (front doors, steps, walls) are unchanged;
- trees 6,023 -> 6,028: 40 placed and 35 gone, off the moved carriageway; 14 re-grounded by -1.2 to +1.7 m; none on
  carriageway or paving; water and landmarks unchanged;
- `test_floors.py` reads every defined region's lines, not only the world's (a region not built is left out and named
  at the end); it measures the on-floor share where a line moves its road (over 1 m off it): Millwood Lane is on its
  floor along 58 % of its length and 65 % of where it moves the road, its 1:8 tapers from 3.6 and 4.7 m taking 65 of
  its 143 m; and the carriageway over the floor where the floor is at least 3 m wide (the A272's V, 15 points in three
  places, is covered by the carriageway, up to 0.34 m over its bottom).
UNVERIFIED in Unreal (budletts is not yet in the world).
## D105.1: A front door's bay is read along its wall's whole run, and may stand across a straight joint
2026-12-10. #105. `roofs._door_on_run` reads the door's point along its wall's run (`_frames`), not along the piece of
wall it lies on. It takes the run's bay nearest the point among the bays whose door lies on pieces that can hold it:
the same door and cell heights, joined within DOOR_TURN_DEG (1 degree), and DOOR_EDGE_M inside them. Two bays within
TIE_M (1 cm) of each other are a tie, and the later bay along the run wins. A door may stand across the joint of two
straight pieces: it is one quad, its foot and head take the joint's corners, and each piece cuts its share of the
notch. The plain cell round it runs on over the run's pieces at its heights. A door's side within JOINT_SNAP_M (1 mm)
of a joint moves onto it, and so does a cell's side within DOOR_EDGE_M (5 cm; it is plain wall). Where no bay of the
run holds the door, its piece is laid out alone, as before. Supersedes D81 in part (its `_door_run`).
Why:
- 1,231 of 6,181 door points sat within 1 cm of a tie: 1,115 at a bay boundary (the middle of a wall with an even
  number of bays) and 116 on a gable end's cut at its ridge. Noise of 5e-5 m decided those, and #96's moved ridges
  moved 36 doors by up to 6 m.
- After: in the synthetic tests (8.5, 7 and 12 m gable ends, turned 23 and 151 degrees), a door is drawn in the same
  place whether the ridge stands 0.55 m off the middle or not, whether the gable is one wing or two lean-tos at the
  same heights, and with 5e-5 m of noise in its point.
- Rerunning #96's comparison (each house's roof fitted alone, then shared): 36 doors moved before, 12 now, the
  largest 5.99 m before and 2.03 m now. Those 12 move because the shared roof changes their storey, windows or floor,
  which this rule does not cover.
Rejected:
- Breaking ties only, still reading along the piece: a ridge moved by #96 still moved 16 doors, because the bays on
  each piece were laid out again.
- A door whole on one piece, the nearest such bay: a gable end with an odd number of bays then never takes its middle
  bay, and a ridge moved across the door's bay moves it 3 m.
- The bay nearer the street for a tie: no better founded than the later bay, and it costs a street reading per door.
Consequences:
- On main 54ec7a7's inputs (ten regions), 805 of 6,181 doors move (13 %). Measured door middle to door middle (the
  review): 758 move one bay (2.9-3.1 m), 7 two bays, and 39 between 0.25 and 3.2 m. Most of those 39 had their piece
  laid out alone before and now stand across a joint in the run's bays; 21 of them stand further from their point than
  before, up to 2.05 m. By kind:
  - 505 of the 1,115 bay ties, and 105 of the 116 joint ties;
  - 195 doors on no tie, read along the run now;
  - 296 doors now stand across a joint.
- 703 sills move by more than 1 cm. Flights: 47 gained, 53 lost, 712 -> 706.
- #96's alone-against-shared comparison still moves 12 doors by more than 1 cm (up to 2.03 m). In every one the
  shared roof changes the storey, and in 9 of them the run as well: that is outside this rule, which holds where the
  heights are the same.
- One door (town-centre 420045089) moves 10.2 m: its new bay had a building in front (#91), so it went to another
  wall, 2.8 m higher, before the wall's other bays were tried (#131).
- UNVERIFIED in Unreal: cameras `world-builder/cameras/105-door-ties.json`.
## D108.6: Mutation checks run through one shared tool, world-builder/mutate.py
2026-12-10. #108. Every lane and reviewer mutates new tests (lessons, Promoted 3), and each wrote its own runner: at
least six on 2026-12-10 (the coordinator two, the reviewers two, buildings, unreal, textures several). Two of them
read nothing: a mutated copy imported the worktree's editable `vuckfield`, so every mutant "survived" (buildings, 20
min), or a scratch build rebuilt the worktree's region (town, 3 min). And a runner's folder named `mut2` was wiped
by another agent's `mut2` in the shared scratchpad.
- `python world-builder/mutate.py <spec.py>`: the spec lists TESTS and MUTANTS (name, path under pipeline/, old,
  new); the tool copies the checkout (pipeline/ without its venv, regions/, world.json) to a temporary folder,
  asserts in the copy's conftest that `vuckfield` is the copy's, runs a baseline that must pass, then each mutant
  (exact-once replacement, CRLF-blind) with building and Blender off; a table, exit 0 only if all are killed.
- The reviewer agent's step 3 and the lane agents' common block point to it; scratch files go in a folder named for
  the lane and session.
Why: the same 60-line runner, rewritten per task, failed in the same two ways twice in one day.
Rejected: mutmut or another package (a new dependency in every lane's venv, and it mutates on its own schedule,
not the lines a change added); real-data mutants in the tool (they need builds: keep mutants' builds, as buildings
did for #81, or mutate captured inputs).
Consequences: verified on #108's 25 mutants (all killed) plus a control that must survive and one that must not
apply. Real-data tests skip in the copy.

## D41.1: Outlines D44 and D59 leave are not moved or trimmed one by one; houses drawn metres off alike are #43's
2026-12-10. #41. The four outlines #41's sheets singled out stay as OSM draws them, and no rule moves or trims a left
outline on its own. Measured on each region's captured check inputs (all 56 left: 34 rejected, 22 shared walls):
- town-centre 471248309 (rejected, `checks`) stands 4.6-7.5 m north-north-east of its building class (BUILDING
  0.44 as drawn, 0.996 moved). Five houses near it that the point cloud does not see as drawn want the same shift,
  6.7-7.4 m towards about (-2.5, -6.6), BUILDING 0.17-0.26 as drawn and 0.96-1.00 moved: Oaklea Way 1, 3 and 5
  (424326290, 304, 293), Church Street 27 (436146305) and 471248310. That is a local offset of OSM, the alignment's
  job (#43), as D49 says of 3 m ones. D49's vote cannot see it: it counts only neighbours seen as drawn.
- 488343698 (Ashgrove, `checks`): open ground where it is drawn. The building class to its north-east is its
  neighbour 439592136's: the best shift (6.0 m) puts it 44.7 m^2 inside that outline. Redrawn from its own share,
  it would be halved.
- 479583825 (`not square`): the point cloud's L has a slanted inner corner, 21 degrees off and 7.5 m long. Cut
  square, it differs from the cells by 21 % (the limit is 15 %). The shift that would put it right (2.55 m)
  overlaps a neighbour by 2.7 m^2.
- 421838035 (Freeman Forman, `group: not square`): its group's union is squared to the row's axes, and the High
  Street bends. That leaves this member with slanted sides (off-axis 0.65). Trimming its north side by 2.5 m would
  put it right alone: the strip is 31.8 m^2 at 10 % BUILDING, and 0.6 m^2 of open ground stays.
Rejected:
- moving a left outline by the shift that puts it right (up to 10 m, D49's test, onto no outline or carriageway).
  It would move 4 rejected outlines, and 8 more if outlines not seen were included. In the patch above it moves one
  house of six: D49's one shared error made jagged. Where the class is larger than the outline, any of a plateau of
  shifts fits: 471248309 has 53 within 0.01 of the best, from 4.6 to 7.5 m;
- trimming one side of a left outline, keeping its other sides (its shared walls among them) exactly. One trim puts
  28 of the 56 right by D44's test, but the trim cannot tell an outline too big from an offset one. It would halve
  ringles-cross 484248781, 782 and 785 (24 of 50 m^2; their row is offset 5 m) and cut 471248309 to its southern
  half. It needs an offset test first, so it stays on #41;
- squaring thresholds: SQUARE_DEG 20 -> 22.5 changes 9 other outlines and none of these four; MAX_SLANT_M 7 -> 8
  changes none.
Consequences: nothing in the pipeline changes. The Oaklea Way patch goes to #43 with its shifts. #41 stays open for
the 56 left outlines, and next for a one-side trim behind an offset test.

## D107.1: The woods' floor is leaf litter only deep in a wood's canopy, as light as a lawn and warm; the grass texture's red is raised to let it be
2026-12-10. #107. Refines D92's woods' floor (`ground.py`, `textures.COVERS`, `photos.GRASS_MEAN`):
- a mapped wood's floor is leaf litter only deep in its canopy: the canopy's share over CANOPY_DENSE_M (8 m) from
  DENSE_FROM to DENSE_TO, as an unmapped copse's (D92's share right overhead, WOOD_FLOOR_AT, goes: past this it moved
  the litter by 0.14 at most on real data, at 33 points in 10 regions). A belt of trees (a riverbank's
  row, a road's strip: 0.54 at 12 m wide; litter starts at about 14 m), a wood's last metres and its single trees in
  a clearing grow rough grass. Over the 10 regions: litter 155.1 -> 104.0 ha, rough grass 31.6 -> 82.8 ha (under
  drawn crowns 2.9 -> 20.4 ha);
- the litter (104, 88, 62) -> (140, 100, 56): linear luminance 0.103 -> 0.150 (the lawn's 0.136: dead leaves reflect
  about as much light as grass), red over green (linear) 1.42 -> 2.06;
- the grass texture's mean (111, 118, 66) -> (148, 118, 66): a vertex colour can only darken, so no tint can be
  lighter or redder than the texture's mean, and the old litter was at it in red and blue. Every other tint's vertex
  colour is lower for it and draws the same colour;
- CROWN_SHADE (12 %) darkens grass under a crown, not the litter: the engine shades the floor under its crowns;
- past its own LIDAR a region reads its neighbours' canopy: the 8 m blur reaches 32 m past a seam, and nursery-lane's
  cached DTM only 10 m past its box (the others' 64 m): harlands and nursery-lane, each carrying its own LIDAR's edge
  on, coloured 3 of their 326 seam vertices 2 apart. A for_region reads 0.2-0.3 s and about 100 MB more.
Why: in Unreal (full check of 2fedd7e) the litter under dense crowns rendered near black, a bluish grey (sRGB
luminance 36-40) that read as tarmac, and sunlit litter under the tree row by the Uck read as sand. Blender drew the
same (28-29 in shade; 139 sandy in sun), so the candidates were tuned there on #107's views: shade 28-29 -> 36-38,
warm (38, 39, 33) where it was (22, 31, 34); the Uck's bank green (106, 120, 86) where it was (136, 122, 100).
Rejected: litter within the old mean ((111, 90, 50): +2 to 3 units in shade, still near black); a woodland-floor
texture of its own (the terrain split per material: a hard edge on the 2 m grid, and the town lane's mesh; still the
step if the owner wants leaves, not tinted grass, #114); more light under a canopy (the unreal lane's exposure; it
would lift every shade).
Consequences: every terrain glb and its texture change; the surround keeps its texture and colours until it is
rebuilt (they go together and draw the same). Not every floor under canopy is lighter (reviewer, built glbs): of a
mapped wood's ground under canopy, the litter (42 %) is lighter (median sRGB luminance 85 -> 107), the litter-grass
blend at its edges (46 %) mostly lighter (86 -> 100, p10 82 -> 88), and the rough grass (12 %) darker (88 -> 81: shaded
grass where shaded litter was); in Views Wood's clearing the floor under canopy is darker (86 -> 81). Brown patches
under single trees in a clearing (#107 called them fine: ground-batch 06, 09) are rough grass now: the owner's call
(#114). Sunlit litter in a wood's gaps is lighter and redder (from the air, an orange floor between crowns). UNVERIFIED
in Unreal until the next check (`world-builder/cameras/107-woods-floor.json`, 7 views).

## D32.2: A region's edges lie on the surround's 25 m grid first, off buildings second; budletts is E 547000-548350 x N 123000-123900
2026-12-10. #32 (budletts joins the world). Every region's bbox lies on the surround's finest ring grid (25 m, D37)
with a whole number of 2 m cells across; among such lines D40 still picks the nearest crossing no building, and where
none is near, one crossing a building by a little, which its region draws over ground carried on past the edge (D41).
Budletts' approved bbox (E 548340, N 123902, chosen off buildings by D40) moves to E 548350 and N 123900:
- north: no 25 m line near the draft's N 123800 crosses no building. N 123900 keeps every building N 123902 did and
  crosses one, Thimble Cottage (w655221458), by 0.4 m in raw OSM, 1.65 m as drawn (the OSM shift moves it north);
  N 123925 would cross two (Lyton, w698775971);
- east: E 548325 crosses none but is an odd 1,325 m across (the 2 m mesh would stop 1 m short); E 548300 crosses none
  and drops the A272's last 40 m; E 548350 crosses one building, w551484989 (548348.5/123824.7, 94 m^2,
  `building=yes`, drawn as a house with a front door), by about 3 m in raw OSM, 1.38 m as drawn. E 548350 is
  ringles-cross's own east edge, so the world's edge runs straight on north and the whole of ringles-cross's north
  edge east of E 547000 is a seam. w551484989 was drawn by no region (its centroid lies past E 548340); budletts now
  draws it (204 buildings, front doors 198 -> 199).
The rest of the definition stands. The cached data was fetched for the approved bbox: the DTM, DSMs and point classes
reach 54 m past the new east edge and 66 m past the north (GroundBeyond's 60 m reach is cut to 54 m on the east);
the OSM 40 m past the east edge (a fresh fetch would hold 50 m).
Why: joined, budletts stopped the surround: `surround.check_aligned` refuses a region off its grid (the rings tile up
to the regions' outline on grid lines; D37), so `python -m vuckfield surround` failed, `build_headless.ps1` would build
the world without it, and 8 of test_surround's 11 tests failed. Standing alone, budletts passed: the surround's test
read only the world's regions. It now reads every defined region, so a bbox is checked when it is defined.
Rejected: a surround that tiles up to edges off its grid (cells cut along the outline, or a strip of finer ground
between the edge and the next grid line: new geometry in D37's rings for one region); E 548300 or 548325 (above);
keeping E 548340 / N 123902 and leaving the world without its horizon.
Consequences: the owner approved E 548340 / N 123902; this moves it on the lane's call (10 m east, 2 m south), to
be confirmed with the join's Unreal pairs. Two buildings stand over the world's edge on budletts' aprons (D41).
The join also lifted the surround's skirt UVs past the Unreal contract's UV_MAX (8,192 tiles): a skirt's u ran along
its loop from the loop's middle (#102), and the 100 m ring's loop round the 25 m ring grew with budletts to 23,400 m,
8,357 tiles from its middle. Its u is now east + north from the world origin's whole tile, as the ground's own UVs:
continuous round every loop (all outlines are axis-aligned); in the built surround the skirts reach 4,179 tiles and
the whole surround 5,572 (a ground v). It mirrors the grass on skirts facing north and west, which #102's u did not:
invisible on grass, to revisit if a skirt ever takes a directional material. The add-region skill's bbox step should
say: 25 m grid first, then D40.
## D127.1: Tarmac is one photographed asphalt at its own scale, flattened, planar UVs; its wear is its vertex colours, by place
2026-12-10. #127 step 1. The carriageway's and bridge spans' tarmac is one photographed CC0 asphalt, worn per vertex by
place (`photos.py`: set ambientCG Asphalt015, Kind "tarmac", TARMAC_MEAN; `textures.py`: TARMAC_TILE_M, TARMAC_VARY,
FLAT; `ground.py`: tarmac_colours, wear; `build.py`: wear on roads.glb):
- the asphalt with its chippings (8-18 mm drawn at 2 m: ambientCG publishes no size), flattened as the grass is (no
  blotch over about 0.3 m: nothing repeats from the air), its mean a weathered asphalt's grey (84, 84, 83) sRGB, the
  lightest it is drawn; procedural at the same mean without the set (CI);
- the merged carriageway's UVs stay planar in local metres (asphalt has no direction); a bridge span's ribbon keeps its
  own (across, along);
- its wear is COLOR_0, a function of BNG alone (a seam's vertices match): grey, 1 down to 0.6 (TARMAC_VARY 0.2), in
  patches of 4, 15 and 60 m (WEAR_OCTAVES), median 0.8;
- platform tops take the texture without wear; the platform edge's strip of tarmac takes the procedural mean.
Why: the procedural tarmac was a flat (62, 62, 66) grey with noise on a 4 m tile: a clean dark ribbon with blotches
repeating every 4 m. UK roads are weathered grey with patches, newer stretches darker. Tuned on Blender pairs
(`127-tarmac.json`'s views): a mean of (100, 100, 98) with wear to 0.7 drew roads as light as the concrete paving from
the air and at eye level (Blender road luminance 0.148 -> 0.276 on Church Street); (84, 84, 83) to 0.6 reads as
asphalt, darker than the paving, and its patches show from the air. Of the carriageways the regions' OSM downloads
give a `surface`, about 2.5 km are not asphalt (compacted, gravel, concrete, paved, paving_stones: mostly service ways
and tracks); they are drawn asphalt too, until a split by surface (#127 step 2) reaches carriageways.
Rejected:
- per-street UVs on the carriageway (#127's plan, item 2): asphalt shows no direction, and the merged surface would
  take a seam at every junction and stretch on bends; markings will be their own triangles (#127 step 4);
- lighter wheel tracks: the carriageway's vertices are the 2 m terrain grid cut by its outline (its top's edges median
  1.94 m, p90 2.83 m): they cannot carry a 0.5 m track (even the 4 m patches sit at the grid's limit: p99 7.5 levels
  off the function between vertices); a texture across the lane would need v scaled by each road's width (3.5 to 8 m)
  and would draw a two-lane road's tracks on single-track lanes;
- a darker gutter within 0.5 m of the kerb in the vertex colours: on the same grid it draws a sawtooth of dark
  triangles 0.1 to 2 m wide along every kerb (top-down preview); the kerb's own face will carry it (step 2);
- ambientCG Asphalt031 (finer: kept for footways, step 2), Poly Haven asphalt_04 (its weathered blotches flatten to
  nothing), asphalt_02 (its cracks repeat in lines every 3 m).
Consequences: every roads.glb changes (a 1K photographic material, 1.2 MB, and 4 bytes a tarmac vertex: +1.2 to 2.0 MB
a region, 16.5 MB over 11), and town-centre's rail.glb (its platform, +1.2 MB). roads.glb is the first glb with some
primitives coloured and some not (paving draws white: no change). The set goes into data/cache/textures with the push:
every worktree's regions read that folder's listing (`inputs.py`), so every lane rebuilds, which the code change makes
anyway. UNVERIFIED in Unreal: cameras `world-builder/cameras/127-tarmac.json` (7 views).
## D131.1: A walled front door takes a free bay of its own wall, unless the next wall faces its street better
2026-12-10. #131. Refines D84 (#91). Where the door drawn on front_door's wall has a building within FRONT_CLEAR_M
straight in front of it (`_walled`), `meshes.building_meshes` now looks first along that wall (`_other_bays`): points
whole bays (textures.BAY_M) along the outline from the drawn door, either way, as far as the outline runs on as one
wall (each corner passed turning by less than roofs.RUN_TURN_DEG, as `roofs._frames` joins a run), nearest
front_door's point first, two within roofs.TIE_M the later along the outline. Each bay is tested where its door would
stand (`_walled_at`, the door's foot moved as far) before the building is drawn with it, then as drawn (a bay that
cannot hold a door draws it in the nearest that can). The first free one takes the door, unless the wall D84 would
move it to faces its street better, as front_door ranks walls (`_facing_rank`, read from each drawn door's middle: a
public road before a road before a street or path, then the nearer to 0.1 m; a tie stays on its own wall). The floor
then follows the door as before (D81, #94). Counted `front_doors_rebayed`, apart from `front_doors_moved`.
Why: #105's tie rule put town-centre 420045089's door in its east wall's other bay, which a building stands in front
of. D84 moved it 10.2 m to the north wall, the floor rose 2.78 m with it, and the east wall's ground floor went blank
under the floor (the -Full on b1741ff, pair `09_towncentre-420045089-old`). Its old bay on the same wall was free.
Measured (eleven regions, building_meshes on inputs captured from 7efcd7b's build, against `git archive 7efcd7b`;
`scratchpad\b16\m131.py`, `cmp131.py`, `chk131.py`):
- Of the 329 doors D84 moves, 2 have a free bay on their own wall. 327 stand on walls where every bay is walled (party
  walls). An independent check slid a 1 m door every 0.1 m along each such wall: 326 have no free place at all, and
  ringles-cross 460995705 has 0.2 m free by a corner, where none of its run's bays falls.
- town-centre 420045089 takes its free bay: the door and its one-step flight are back on the east wall, the floor
  2.78 m lower. town-centre 437671717 does not: its free bay is on the end of a staggered terrace (front_door read its
  wall from the middle, through the next house), facing a path 23.3 m off; the wall D84 gives it faces a path 4.6 m
  off, in a row with its neighbours' doors.
- Walls a raised floor leaves blank: against the same inputs with D84 off, D84's 329 moves raise 148 floors (3 by
  over 1 m, 1 by over 2 m) and lower 180. One building has facade walls whose lowest window row stands 2 m or more
  over the ground along them because of it: 420045089, two walls. Now none: 140 such walls in the eleven regions ->
  138, as with D84 off.
- Nothing else changes: every other door, floor and flight is as before. Buildings drawn in town-centre: 3,927 ->
  3,929; building_meshes 36.4 s before and after (photos off in both).
Rejected:
- The free bay always (the issue's "done when"): it puts 437671717's door on the stagger, off the row of doors.
- Every wall D84 picks again also trying its own bays: it changes no door in the eleven regions.
- Drawing each bay to test it: a party wall's every bay is drawn, a building each, for nothing (town-centre 166 more
  buildings drawn, ringles-cross 179, about 1 s each); the test where the door would stand skips them.
- Each bay's floor from the ground at its point (as D84 does for a new wall): the same floors in every case, since the
  floor follows the drawn door.
Consequences: #131's "done when" (a walled door stays on its wall wherever one of its bays is free) holds except where
the ranking keeps #91's wall (437671717 today): the owner's call when #131 closes. The walk drops outline edges under
roofs.GRID_M, as roofs does (8 real outlines have 1e-6 m jogs; none of them has a walled door). UNVERIFIED in Unreal:
cameras `world-builder/cameras/131-walled-doors.json`.

## D125.1: The photographic texture maps are made once and kept in build/textures, keyed by what makes them
2026-12-10. #125 (and #135, narrowed). A build run from the command line (`python -m vuckfield build <id>`, so
`build changed` and the Unreal check's pipeline too, and `surround`) keeps each photographic material's three maps,
as the glb stores them (JPEG), in `build/textures/<material>-<key>.<base|normal|orm>.jpg` (`textures.DISK_CACHE`, set
in `cli.main`):
- the key (`textures.key`) hashes the code that makes the maps as the process imported it (`CODE_KEY`: textures.py
  and photos.py, line ends read alike, and the versions of numpy, scipy and Pillow; a test holds the two files'
  imports to each other, region's CACHE_DIR and those packages), the material, and each kind it is made of (both
  storeys of a clad facade, a cap's covering) with its parameters (`photos.Kind`) and its set's pinned files; any
  change makes a new entry, and writing it removes the material's entries of that role with other keys;
- a build that finds the entry reads it (no photograph read, nothing made); one that does not makes the map, writes
  it to a temporary file and links it into place (`os.link`: whole, and never over an entry already there), then
  reads back whatever entry is there: when builds running at once (`build changed --jobs 3`) each make one, the first
  written stays and every build uses it;
- `maps()` of a photographic material decodes the entries; trimesh writes them into the glb and `glb.name_images`
  replaces them with `encoded`'s bytes, as before;
- in-process callers (the tests, conftest's builds, `tools/street_ground.py`) keep `DISK_CACHE = None` and make the
  maps in memory as before (an autouse fixture holds the tests to it): tests swap sets and module constants
  (PHOTO_PX) that no key on files can see, and must not write into the checkout's build/textures.
Where: under build/ (D17: never committed), one per checkout, so two lanes' builds never write the same cache; not
data/cache, one junction for every worktree, whose textures/ listing is every region's data input (a file there
makes every region of every worktree stale; lessons, #127).
Why: every region builds in its own process, and each made the same 29-35 photographic maps again (67-74 s a region,
about 12 CPU-min a full rebuild: the unreal lane's profile). Measured on eec1147 (the reviewer): a fresh process
makes all 36 photographic materials' 108 maps in 65.8 s and reads them from the cache in 0.6 s; the entries of one
code version are 108 files, 26.8 MB. And #135: a map made twice can differ by a level where a float32 value lies one
step from a rounding edge (roof_clay's green at 71.4999957 of 255), which no rounding rule removes. Within a checkout,
every build now reads one entry until its inputs change, so its regions carry the same bytes; an entry remade (a
change to its inputs, a fresh checkout, another worktree's cache) can still come out a level apart, and the cause of
#135's one-in-fifty wobble is still unknown (#135 stays open, narrowed to that).
Rejected:
- the decoded maps kept losslessly beside the JPEGs: 7 MB a material (28 MB a clad facade), about 1 GB a checkout,
  and nothing reads them but trimesh, whose images name_images replaces;
- float64 synthesis (#135's other cure): about twice the photo caches' memory (1.5-3 GB a build process, 3 at once),
  and still made afresh in every region;
- the code part read when the first map is made: a build reaches it minutes after import, and an edit or a rebase in
  between filed the imported code's maps under the edited code's key (reviewer, round 1);
- a key from the syntax tree (D108.7's code part): a comment edit of textures.py or photos.py remakes the maps once
  (about 70 s), cheaper than the risk of a second hashing rule; the files are hashed as they are;
- `os.replace` into place: on Windows it fails while another build reads the entry, and elsewhere the last writer
  would win, so two regions could carry different bytes;
- the cache for in-process callers too, keyed on more: a test that swaps a module constant would read a stale entry.
Consequences: nothing drawn changes: all 138 glbs of the 11 regions byte-identical to main's build (91 image names,
one hash each across every region, T_roof_clay too); no camera file. A rebuild after a change to anything but
textures.py or photos.py no longer makes the maps: in the first build (3 at once, under two other lanes' builds),
the 8 regions built after the cache filled took 12-41 s less each (forge-rise 59 -> 18 s). Not covered: a corrupt
entry is read until deleted by hand (it fails loudly when decoded); entries of renamed materials stay.
## D108.7: The code part counts what Python runs: comments and docstrings rebuild nothing; a build drops its record first
2026-12-10. #108, #130. Refines D108.2.
- `inputs._code`: a Python module under pipeline/vuckfield contributes its syntax tree (`ast.dump`, no positions)
  with every module, class and function docstring removed; any other file, or a module that does not parse, its
  bytes (CRLF read as LF). A comment, a docstring or a blank line changes no record; a name, a constant or a string
  that is code does.
- `build.build` deletes its `out` folder's `inputs.json` before it reads anything (#130): a build cut short leaves
  new glbs and no record, so `build changed` rebuilds it instead of reading the old record as current.
Why: textures' #107 rebuilt all 11 regions four times (11-13 min each) after review rounds, partly for words: each
comment or docstring fixed in ground.py made every region stale. An interrupted build kept the record that vouched
for its predecessor (the unreal lane's review of #122).
Rejected: hashing the compiled bytecode (it carries line numbers: a comment line above a function moves them);
ignoring comments by regex (strings with `#` in them).
Consequences: every record made before this reads stale once (the code part is computed another way): pushed at a
pause, so each lane rebuilds once at its next session's start, not mid-session. A module's tree is parsed once per
text per process (50x the cost of hashing it; `stale()` reads every region). A test fails if build code reads
`__doc__`, `inspect`, line numbers or tracebacks (the assumption this rests on). The record goes before the first
fetch, not the first write: a build that fails offline drops a record that still matched (one rebuild for nothing),
the simpler rule. Review PASS-WITH-NOTES, notes fixed; 13 of 13 mutants killed (`world-builder/mutate.py`). The
saving is between review rounds: of main's 129 commits that changed the code part, 1 changes nothing now.
- The data part lists only the texture sets `photos.SETS` pins, not the whole `data/cache/textures`: a candidate set
  fetched into the shared cache to try (textures, #127) made every region of every worktree stale (lessons
  2026-12-10, textures). 2 of 2 mutants killed.

## D108.8: The four lane agents are written from one common block by world-builder/lane_agents.py; lessons that repeated go into it
2026-12-10. #108. The lane agents (`.claude/agents/<lane>-lane.md`) share one block of rules; it was kept in a
scratch file and regenerated by hand five times on 2026-12-10. `world-builder/lane_agents.py` holds each lane's head,
`world-builder/lane_agents_common.md` the common block; `python world-builder/lane_agents.py` rewrites the four, and
check.py fails when they are out of step. Added to the block from the day's repeats: gate once after the last rebase
(three lanes re-ran pytest after a rebase under it); build the gate after the push turn starts (three pre-built gates
went stale when another lane's pipeline push landed first); a `git archive` baseline has no texture cache (photos
off: a "slowdown" chased for 20 min, buildings #131); the PC rule follows the editor, not a message. The add-region
skill puts a bbox on the surround's 25 m grid before D40 (budletts' bbox was moved at its join, D32.2). The
record-decision skill: squash edits of your own entry before a rebase (union merge kept D32.1 twice). The coordinate
skill: call a check after a queued push lands, warn before checks only, change agent files at pauses.
Why: each of these cost the lanes time twice or more in one day (numbers in world-builder/memory/retros.md).
Rejected: a lane agent built from includes at load time (agent files are plain markdown; a generated file and a
check do the same with no new mechanism).
Consequences: agent files are edited at a pause (rewriting them mid-session dropped the four types from the
coordinator's spawnable list).

## D101.1: Where two ways of a road meet at a bend, the pavement goes on round the outside of the bend
2026-12-10. #101 (with #137). Where two carriageway ways end at one node, `band` cuts each one's band square there.
On the inside of the bend the two bands overlap. On the outside they left a wedge of grass from the kerb to the back
edge, with a block end and its kerb face on each side (Mallard Drive, harlands 548188/120157).

**The rule** (`streets.bend_fills`, appended to the bands in `plan`):
- **Which pairs.** Each pair of way ends at a node inside the plan's reach, turning by under BEND_MAX_DEG (135 deg),
  where both ways kept a band on the outside of the bend. `sided` says which sides kept one, by each way's own
  left/right and direction.
- **What it draws.** The band carried round the node: a ring from one band's end cap to the other's, between `band`'s
  edges (KERB_OVERLAP_M inside the kerb to PAVEMENT_M out), in BEND_SEG_DEG (22.5 deg) steps, as `band` rounds a way's
  own bends.
- **Treated as a band.** It is cut off both ways' decks and added to `bands`, so the carriageway, buildings, no-room
  strips (D78) and the frontage closing all treat it as one. It is in `paved_near`, so the ground is shaped for it.
- **Not where another way leaves on the outside.** No fill where any other carriageway at the node, ending there or
  running through it (by both its directions), leaves on the outside of the bend. That is a side road's mouth.
  - Round a node, only the two ways either side of a gap over 180 deg make a bend, on that gap. At a T-junction that
    is the two ways of the road the side road joins, on the far side.
  - A way running through the node makes no pair of its own: its band bends with it.
- **Where the road also widens.** The ring is the narrower band's. The wider band's cap stands out past it, as where a
  road widens on the straight (D88: not an end).

**Measured** on main 0e3a9b7's build against this change's. The candidate build is the town worktree's; the baseline
is the unreal lane's -Quick pipeline build of 0e3a9b7.
- **65 fills; the paving drawn grows by about 55 m^2.** The paving's built top grew:
  - harlands +15.6 m^2 (Castle Rise into Castle Way, 81 deg, +10.4; Mallard Drive +2.2; Bullfinch Gardens +2.0);
  - nursery-lane +12.8 (Madisson Court into Nightingale Rise, 74 deg, +9.6);
  - west-park +10.4 (Markland Way into Hart Close, 89 deg, +9.4);
  - town-centre +13.0 (Baker Court, 40 deg, +5.2; Downland Copse +2.5);
  - budletts +1.45, ringles-cross +0.87, new-town +0.34;
  - hempstead -1.54: see Consequences;
  - forge-rise and new-barn-lane byte-identical.
- **Band ends 2 fewer, none new.** The two gone were notch sides at bends where a footway joins, which D88's NOTCH_M
  rule missed: town-centre 547082.0/121949.5 and west-park 546334.8/121229.7.
- **Terrain: 8 vertices moved,** all under or beside a fill:
  - harlands 547961/119791: 3 vertices, +0.05 to +0.16 m;
  - nursery-lane 547668/119924: +1.000 m, the Highlands Avenue loop's corner. It had stayed at the hillside's 58.77
    between pavements levelled at 59.81, and is now levelled with them. The nearest building is 4.8 m off; the steepest
    slope to a neighbour went from 27.8 to 32.7 deg;
  - nursery-lane 547780-2/119994: -0.35 and +0.09 m;
  - west-park 546331/121228: 2 vertices, -0.25 and -0.29 m. They are 6.5 m from water and stay over its 22.0 m.
- **Unchanged:** buildings (positions, doors), water, manifest counts and walks, bridges and decks, the world level.
- **Seams:** three fills sit at nodes in two regions' reach. Both regions draw the same polygons on them.
- **Tests:** test_streets and test_bridges cover each of these:
  - one way bending as two ways: both hands, every direction, and against a single way;
  - two widths;
  - a band on one side only;
  - side roads ending at the node or running through it, with or without a band, on the outside or the inside;
  - limits: the reach and the turn;
  - decks.
  Mutants: 25 of 26 and 6 of 6 killed. M3 survived: off one way's decks only, equivalent, because a node inside a
  footprint joins two of its ways.

**Rejected:**
- **The convex hull of the two caps** (the session 17 prototype). It sags inside the back edge, so the pavement
  thinned to about 1 m round an 81-deg bend.
- **A veto only where a third centreline crosses the wedge.** It missed side roads leaving on the outside but not
  through the notch. At River Way (town-centre 547319/120944, a service road out of a 36-deg bend) it paved 2.1 m^2
  into the service road's mouth. It also filled each pair of a T-junction's side road with a main way: rings of 12-15
  m^2 under the other way's band.
- **A ring from one width to the other.** At a slight turn it drew a sliver along the wider cap. It also made 0.35 m
  of that cap a new D88 end, which ramps (Millwood Lane, budletts 547302/123776, 2 deg, 2 m into 5.5 m).
- **Drawing each band from the road's joined line.** Way ids feed landmarks, sidewalks and no-room strips; this is
  bigger for the same result.

**Consequences:**
- **D88's NOTCH_M rule now acts only past BEND_MAX_DEG,** and the two ends above are gone (D88's revisit trigger). No
  bend in the town turns over 89 deg.
- **Fills at deck ends add paving on the ground beside the deck,** about 1 m^2 at Buxted Road (budletts
  548260/123578), as the bands' outer parts already lie there (#42).
- **Hempstead's built paving is 1.54 m^2 less.** The plan's polygon at 547905/120760 (the town-centre seam) is
  unchanged, but its ring now starts at another vertex. Earcut then re-triangulated a steep, buried, non-planar
  pavement there: the bank in front of the Framfield Road terrace, #97. Its seam vertices are unchanged.
- **One tree added in hempstead** (547903.3/121431.5): the trunk nudge reacted to a 0.0004 m^2 fill sliver.
- **#137 is folded in.** `bridges.find_decks` now takes candidates within reach + EXTEND_M + half the bridge's width,
  so a footprint whose end corner lies past a bend in its approach is found. Every region's bridges and decks are as
  before.

UNVERIFIED in Unreal: cameras `world-builder/cameras/101-bend-wedges.json` (8 views). Blender pairs are in
`c:\source\vuckfield-town\previews\b101\after\pairs\`. Revisit if a bend reads wrong at eye height, or if a region
brings a turn past 89 deg.
## D59.1: A home fitted flat with scaffold standing on its deck is a 2020 shell: the default roof, from the point cloud's see-through tops
2026-12-11. #59. Completes D54. Ridgewood's estate was half built when the EA flew on 2020-01-20. D54 gave the
default roof to the shells the point cloud does not see; six it does see stayed flat among pitched houses: 53 and 55
Trefoil Way at 4.5 m, 18 and 20 at 2.8 m, and the blocks of flats at 23-33 (2.9 m) and 35-51 (two flat wings, 3.0 and
3.4 m). Each is a deck (a first floor, or a wall plate's boards) with a scaffold round it: guard rails about 1 m over
the deck and the next lift about 2 m over it, which the laser saw through (returns of pulses that came back more than
once). A flat roof has nothing see-through standing on it.
- **Data:** `tools/point_classes.py` also writes `data/cache/<region>/point_tops_2020.tif` (0.5 m, the grid of the
  point classes, uint16): per cell, the highest return of a pulse with more than one return, in cm above the region's
  DTM; 0 where none (`outlines.PointTops`, `outlines.load_tops`: missing, said on stderr, an error offline; refused
  when it does not cover the region). In the CI seed. The point classes are not rewritten.
- **Rule** (`roofs._scaffolded`, in `fit_roof` with `tops`): a home (a house kind, small `building=yes`, or
  apartments) fitted flat, or as wings that are all flat, not tagged `roof:shape=flat`, is a shell when its deck is
  flat (`DECK_SHARE` 0.8 of its LIDAR samples within `DECK_WITHIN_M` 0.25 m of the roof as drawn) and tops stand
  `RAIL_M` 0.6-2.2 m over the deck in the cells over the outline and `SCAFFOLD_REACH_M` 0.6 m round it (read where the
  building stands, as the fit reads it; a cell past the walls is read over the highest wing within that reach),
  `SCAFFOLD_M2_PER_M` 0.15 m^2 of them per metre of outline. `fit_roof` returns None: the kind's default roof.
  Manifest `roof_shells`: `not_seen` (D54), `scaffolded`, and `point_tops` (whether the raster was there).
Why: "flat among pitched neighbours" is no rule (21 of town-centre's 22 flat houses pass it, #59); the street's age
reads the neighbours, not the building. The points themselves tell a deck under scaffold from a roof.
Measured (eleven regions, every `fit_roof` call captured from a build of 8c759dc, refitted with the tops; every
flat roof's points read from the LAZ; `scratchpad\buildings-s17\rule59.py`, `refit59.py`; the review recomputed the
tops from the LAZ on its own, 0-3 cells in 4.4-5.7 million differing by 1 cm, and evaluated 1,553 flat or complex
roofs, owned and across seams):
- 95 buildings are fitted flat or as flat wings. The rule takes the six named and nothing else: their rails read
  0.18-0.45 m^2/m (55 passes by 0.031, about four cells) on decks of 0.86-0.98. The nearest others:
  - town-centre 27 Church Street (not seen as drawn; its local offset at the 1 m search's limit): 0.17 from a
    tree's branches, held only by its deck share (0.39);
  - town-centre 25 Woodlands Close, a pitched roof fitted as flat wings: 0.05 at 0.78 (0.12 before the review's
    fix read the cells past its walls over its highest wing);
  - a commercial unit on Bell Lane (no home; perhaps itself building in 2020): 0.22 at 0.72;
  - among homes with a deck as flat, the most is hempstead 513100938 (0.86) at 0.06; it would turn at a reach of
    1.5 m (0.17).
  Loosened (0.10 m^2/m, a deck share of 0.70, rails 0.5-2.5 m), the rule takes no other building.
- Every other `fit_roof` result in the eleven regions is unchanged (refitted, compared field by field). Ridgewood as
  built against main's: buildings.glb changes in those six buildings only (728 triangles), every other file byte for
  byte; doors 218 at the same feet (18 and 20's doors 2.47 -> 2.09 m tall, the flats' 2.35 -> 2.51 m); flat roofs
  7 -> 2, from the LIDAR 124 -> 118; 53 and 55 now pair as a semi (wall pairs 50 -> 52), so 53 takes 55's render
  (D76); roof materials felt 7 -> 2, clay 104 -> 107, slate 117 -> 119 (D39's mix and D60); 96 ridge-cap triangles
  more (the textures lane's caps, 9 cm over each new ridge).
- The 1 m composite DSMs cannot carry it: first-return cells 0.6-2.2 m over 53's and 55's decks read 0.11-0.12 m^2/m,
  a real flat roof (new-town 449581754) 0.31. Nor can the point classes' counts (55: 4 % unclassified).
Review: PASS-WITH-NOTES. Fixed before the push: a cell past the walls was read over the lowest wing (now the highest
within reach); tests for a hedge out of reach, flat wings read through a shift over a stepped DTM, a pitched wing
under scaffold, `make()` on a small point cloud, the stale tops' four edges, `roof_report`'s fits, and the manifest's
`point_tops`. Re-check: PASS, the same six over all 1,553. Mutants: 24 of 24, 11 of 12 and the reviewer's 14 of 16
(the survivors only lower the reading, towards refusing). The `make()` test needs laspy, which CI does not
install: it runs where the tool can run.
Rejected:
- Raster features from the DSMs or the class counts (above).
- The returns' classes (unclassified or vegetation over the deck): a taller wall beside a low roof is often
  unclassified; see-through returns only.
- A count of returns rather than cells: one raster per region is enough, and the tops are what the pipeline can read.
- No home restriction: nothing else passes today, but a commercial roof is flat by default anyway.
Consequences: the four houses take the house default (5.2 m to the eaves, a gable along the long side, tops
6.8-7.2 m, as the street's 16 other default-roof houses, 7.0-8.4 m). The two blocks of flats take the apartments'
default, 9 m to the eaves, tops 12.9 and 14.1 m: taller than any LIDAR-fitted block of flats in the eleven regions but
one (their tops: median 8.6 m, max 13.9 m). Nothing in the data says how tall they were finished (an OSM
`building:levels` tag would); the apartments' default is its own question (an issue). A flat roof under repair with a
scaffold on it in January 2020, railings round a roof terrace, or a hedge a metre over a deck by its walls would turn
pitched too: none in eleven regions; the deck share and the reach are the only guards. Two flat outlines in
ridgewood's Sawmill Close (1322256901, 1322256897; `building:levels=2`, among neighbours the point cloud does not see)
may be shells too: no scaffold reads on them, and #59 names them. The tops file goes into the shared cache for every
region with the push (only the new file; budletts' point classes, made for its earlier bbox, stay as they are), and
into the CI seed before it. UNVERIFIED in Unreal: cameras `world-builder/cameras/59-trefoil-shells.json`.
## D106.1: A gable houses share counts its courses down from its ridge; every other roof from its eaves, as before
2026-12-11. #106. Refines D87 (#95). The wings #96 (D91) fits to a gable that a semi's or a terrace's houses share are
marked `Wing.shared`. That covers each house's one gabled wing widened to centre the shared ridge, and the two lean-tos
it draws in place of any other shared gable (a free gable, or a gable among a roof's other wings, which stay
unflagged). `roofs._course_origin` gives such a wing's
slopes v = 0 at its ridge (`roof.ground + wing.ridge`, negative below it). Every other wing keeps v = 0 at its eaves:
#95's whole course there. `_roof_uv` takes that height (`origin_z`) in place of the eave. The flag survives
`building_part_groups`' move to local metres (`dataclasses.replace`).
Why: a terrace's houses differ in depth, so their wings' eaves stand at different heights on the shared planes. Courses
counted from each house's eave missed across the party wall by that difference, modulo the gauge (#96's review: within
a tenth of a course on 48 % of level walls). The shared ridge is one line at one height for every house on it.
Measured on the 11 regions' building_meshes inputs, captured again with this code (`textures-s9\scripts\cap106.py`:
the earlier captures predate the flag), against a `git archive` of main:
- party walls of two touching houses with the same tiles, read every 0.25 m where their roofs meet within 1 cm (the
  reviewer's `rev106m.py`, its walls as #96 counts them), median within a tenth of a course: in one plane (normals
  within 0.1 degree, 868 walls) 65.4 % -> 99.5 %, within a quarter 92.5 % -> 100 %, 296 better and none worse; within
  1 degree (930) 63.4 % -> 97.2 %, the 900 on a shared ridge 64.3 % -> 99.4 %. Three walls got worse, none of them in
  one plane: two where a house counts from a ridge it shares with its other neighbour, and one shared pair whose
  planes are 0.2 degrees apart.
- the 4 one-plane walls left over a tenth: three shared walls whose roofs stand 5 to 7 mm apart at the wall (#96's
  geometry), and one pair #96 did not share.
- eave length on a whole course (within 0.05), by the flag (the reviewer's count; 1,641 houses flagged, 45 of them
  complex roofs with other wings unflagged): unflagged wings, 105,331 m, 74.76 % -> 74.76 %, bit-identical (0 of
  23,724 such roof pieces' UVs differ); flagged wings, 17,970 m, 53.3 % -> 10.4 %.
- edges between two wings of one pitch: the 9 sloping ones (hips and valleys, 23 m) are unchanged. At the 1,122
  level ridges between a gable's two lean-tos, both slopes now end in a whole top course under the cap.
Rejected:
- Counting every roof from its wing's ridge (this branch's first version, bfe6a6f). It aligned the shared walls as
  well, but it cost every roof not on a shared ridge its whole eave course, 85 % of the eave length, for nothing. The
  reviewer measured eave length on a whole course falling from 71.7 % to 10.1 %.
- Absolute heights (v = z / sin(pitch)) for every roof: the same cost to unshared roofs. With the exact plane's sine
  it aligns about as well on shared walls (the reviewer: 99.7 % against 99.5 % in one plane, 96.6 % against 97.0 %
  within 1 degree).
- The chain's lowest eave as every shared house's origin: a whole course at one eave per terrace, for a course height
  #96 would have to work out per chain and carry on each Roof. The ridge is already on every wing; only a flag is
  new.
- Each slope's own drawn eave: it fixes the widened wings' mid-course eaves, not the offset across a party wall.
Consequences:
- Only houses on a shared gable change: every region's buildings.glb (their roofs' v). Other roofs, the caps and the
  landmarks are drawn as before.
- On a shared gable, each slope's eaves now end in a part course, 0 to one gauge (110 mm of clay, 200 mm of slate) up
  the slope. The top course under the ridge is whole, and the cap covers it (`RIDGE_CAP_M`, 0.16 m of each slope: all
  of a clay course, most of a slate one). Real roofs set out from a whole course at the eaves instead. Revisit if the
  owner sees the part course.
- `textures.py` still says, in two comments, that roof v runs up the slope from the eaves. The fix waits for the lane's
  next textures.py change: a comment edit changes `textures.CODE_KEY`, which remakes every texture map (#135).
- UNVERIFIED in Unreal: cameras `world-builder/cameras/106-courses.json`, five party walls that were 0.37 to 0.50 of a
  course out.

## D127.2: The paved surface is cut by what it is made of in `plan` (Streets.paved_by), and drawn one top per piece with skirts on its outline only

2026-12-11. #127 step 2, the town lane's part; review rv127 (FAIL twice, fixed).

**Context.** In #127 step 2 the textures lane draws footways by their surface:
- sealed (`footway`), flags (`paving`) or unsealed (`path`);
- with the kerb's face apart.

Town agreed (#127, 2026-12-10 17:19) to make the split as a partition of `Streets.paved`. `paved` stays whole for
shaping, and skirts go only on its outer rim. The design and its review (rv127, FAIL, then fixed) are on #127.

**Decision.**
1. **`plan` makes `Streets.paved_by`.** It maps SURFACES to polygons: a partition of `paved`, cut on the bbox as
   `paved` is. The first rule that holds:
   1. a footway's tagged surface (flags / sealed);
   2. within SHOP_REACH_M (8 m) of a shop, mitred with limit 1.42: bands and frontage fills are flags;
   3. other bands and fills are sealed;
   4. tagged unsealed, after the bands (a gravel path ends at a pavement's back);
   5. within reach of a shop, anything else is flags;
   6. an untagged path, footway or bridleway (not a sidewalk or crossing) out of the town is unsealed;
   7. the rest is sealed.

   Rule 6 cuts each segment between two nodes into equal pieces of at most 10 m. A piece is judged at its middle by
   `ground.Ground.in_town`: the lawn's share is at least 0.5. Two regions warp a seam's nodes alike (D22), so they cut
   a path there alike.
2. **Each rule's area is grown 5 cm and cut on one 1 mm grid** before the pieces are cut from `paved`; unsealed is
   cut by flags. No piece edge runs a hair from `paved`'s own (GEOS misread one such sliver as a 38 m^2 overlap).
   No two rules' areas overlap by half a grid (1e-4 m^2 in harlands and west-park).
3. **A part of a piece narrower than 10 cm** (2 x area / outline) joins the piece beside it.
4. **`street_meshes` draws `paved` with `paved_meshes`.**
   - One top per piece; heights are functions of position, and vertices are shared across pieces.
   - A skirt only on rim edges within RIM_M of `paved`'s outline, keyed by side (`kerb` on a carriageway's edge,
     `edge` elsewhere) and by the piece it hangs from.
   - Materials come from `PAVED_MATERIALS[piece]` and `SKIRT_MATERIALS[(side, piece)]`, all `paving` until the textures
     lane sets them.
5. **build.py reads ground.py's cover before `plan`.** The manifest counts `paved_m2` per piece and
   `paved_by_error_m2`.

**Alternatives.**
- **Shopping street = frontage fills + the bands they touch** (the 17:19 terms). That made 30 % of town-centre's
  paving flags, and whole residential bands.
- **A per-way vote on the cover in build.py, or pieces from a way's first node.** Each region sees a different stretch
  of a way crossing a seam, or warps its far nodes differently.
- **Cutting pieces as `paved` ∩ each rule's bodies.** The bodies' edges are `paved`'s edges: slivers and GEOS
  misreads.
- **Splitting the one drawn top's faces by piece afterwards.** Its faces straddle the pieces.

**Consequences.**
- Until the tables are set, roads.glb keeps one paving primitive and draws what it did, with one change for the
  better.
  - Faces that merged near-duplicate points made zero-area are dropped before the outline is read. That draws
    about 50 m of pavement-edge skirt main had lost: hempstead 20 m, budletts 9.5 m.
  - The same guard in `surface_mesh`, for the tarmac and landmarks, is #143.
  - Cameras: `127-paved-by.json`.
- #142: thin strips of one piece along another, due before the materials differ.
- The paving's triangles along the pieces' boundaries grow 0.1 to 0.9 %.
- A few vertices on the new boundaries take their exact kerb-cap height (up to 8.7 cm from the interpolated one).
- Measured on the 11 regions: footway 245,132 m^2, flags 9,061, unsealed 52,914 (16,180 by tags alone).

## D59.2: A home whose outline stands in a larger building the point cloud saw takes the default roof, as built since
2026-12-11. #59. Completes D54 and D59.1. Sawmill Close (ridgewood) was built after the EA flew in January 2020, on the
site of the sawmill's sheds. Seven of its nine houses the point cloud does not see (D54: the default roof). Two,
1322256901 and 1322256897 (both `building=house`, `building:levels=2`), stand partly over sheds it saw: the LIDAR over
them is the sheds' low roofs (2.5-4 m), and open ground covers the rest of each outline. The sheds run on past the
outlines' four sides by 9.3, 7.8, 11.7 and 0.7 m (901) and 11.0, 11.5, 3.7 and 8.7 m (897), reaching 14.9 and 14.4 m
out (measured in each outline's frame by the review). They were fitted flat at 3.23 m, and as a flat wing at 2.06 m
with a lean-to at 2.99 m, among pitched two-storey neighbours. They are no shells (no scaffold reads on them, D59.1):
the roof fitted is another building's.
- **Rule** (`roofs.fit_roof`'s `replaced`, from `build.py` and `tools/roof_report.py` through `outlines.runs_on`): a
  home (`roofs._is_home`: a house kind, a small untyped building, or apartments; D59.1's test) whose outline check is
  rejected with `outlines.RUNS_ON` ("runs on past the window": at least `EVIDENCE_M2` / `EVIDENCE_SHARE` of open ground
  more than `EDGE_M` inside it, and the building class beside it running on past `GROW_M`, 12 m) takes its kind's
  default roof, whatever shape the LIDAR fits (one shape or wings). Checked after the LIDAR samples (a home the LIDAR
  shows nothing of is not counted). Manifest `roof_shells.replaced`.
- Not covered: a group's union rejected so (`shared-walls`, why `group: runs on past the window`): none in eleven
  regions, and no shared-walls member runs on judged alone either (the review). The region test fails on the first
  one, to be looked at.
- **The verdict does not prove "built since".** The review built synthetic point clouds: an existing pitched house in
  a terrace OSM leaves unmapped, its outline drawn 3 m off its walls, is rejected as running on too and would lose a
  close fit (eave 5.53 m, rise 2.5 against 5.0 and 3.0) for the default. 2 m off, mapped neighbours, a mapped factory,
  or an unmapped one 4 m away do not trigger it. The region test (every built region's `roof_shells.replaced` and
  `outlines.left`) fails on any new one: look at it in the points before naming it.
- **901's verdict is thin:** its open ground deep inside is 10.25 m^2 against the 10.0 m^2 threshold (one 0.5 m cell
  is 0.25 m^2); moved 0.5 m it reads ok in 4 of 8 directions and would be fitted flat again. 897 has 8 m^2 to spare
  and reads rejected in all 8. An OSM edit, a new alignment or remade point classes can flip 901; the test's
  `REPLACED == SAWMILL` then fails.
Why: the outline check already reads this (an outline the point cloud shows wrong, and a larger building where it
stands); it is the only verdict that does. "Flat, tagged two levels" is no rule (the review of D59.1 counted 95 flat
roofs, and town-centre's rear blocks fit flat at 2.5-2.8 m among pitched houses, #59).
Measured (eleven regions; every outline check and every `fit_roof` call captured from a build of 8c759dc,
`scratchpad\buildings-s17\cap\`; `buildings-s18\scan59.py`, `refit592.py`; side and plan views of the points,
`side_saw.png`, `plan_saw.png`):
- 8,778 outline checks (a building near a seam checked by both regions): 2 rejected as running on, both these. Of
  6,716 buildings fitted, these two change and no other (every other call takes `replaced=False`, the code path as
  before).
- Ridgewood built against main's (a5c2c24; the review built both sides again from git archives): buildings.glb
  changes in those two only, every other file byte for byte. Roofs from the LIDAR 118 -> 116, from tags 7 -> 9; flat
  2 -> 1, gabled 146 -> 148, complex 34 -> 33 (two wings 16 -> 15); felt 2 -> 1, slate 119 -> 120 (1322256897 stays
  clay; the 2009 photo reaches none of the close); roof material sources flat 2 -> 1, default 222 -> 223. Walls:
  1322256901 buff brick -> red brick with a weatherboarded upper storey (D76 reads the roof fitted alone: the house
  table, as its neighbours'); buff 35 -> 34, weatherboard 17 -> 18. Doors 218 at the same feet; 897's 1.81 -> 2.23 m
  tall (it stood under the 2.06 m wing), 901's 2.40 -> 2.25 m. All nine houses of the close now have eaves at 5.70 m.
- The push gate (every region rebuilt on 73a3168, against a copy of the unreal lane's build of it, its code part
  checked): ridgewood as above; every other region's files byte for byte, its manifest differing only by
  `roof_shells.replaced: 0`.
- UNVERIFIED in Unreal: cameras `world-builder/cameras/59-sawmill-close.json`.
## D136.1: The region levels take the world's 0.5 + 0.5 s settle, measured within each view's own noise
2026-12-11. #136. Amends D121.2 as its Consequences asked (own noise first, then the cold pass against it, per view).
- `automation.REGION_SETTLE = (SETTLE_AFTER_MOVE, SETTLE_AFTER_LOAD)`: every region level's viewpoints settle 0.5 s
  after the move and 0.5 s after the loads, at least 50 frames each, as the world level and the cameras have since
  D121.1. Every shot still waits for its whole PNG. `REGION_SETTLE` stays its own name, so a revert is one line.
- Measured, each level a cold 0.5 + 0.5 s pass, then two 2 + 4 s passes, in one session, every viewpoint once a pass
  in manifest order (as a check meets them); the checks' own metric (quarter size, a channel over 24/255):
  - town-centre (b1741ff, `experiments\noise-128-town-centre`): own noise (2 + 4 against 2 + 4) median 0.004 %, max
    0.036 % (river-uck); cold against the nearer 2 + 4 shot median 0.002 %, max 0.022 % (river-uck); mean luma within
    0.03. The river views D121.2 stopped on now read inside their own noise (likely because their banks are
    grass since #107; not measured).
  - forge-rise, the wooded level (the 8c759dc full's, `experiments\settle-136-forge-rise`, 2026-12-11 03:52): own
    noise median 0.000 %, max 0.008 %; cold median 0.000 %, max 0.005 % (seam-north-bridge-farm-road); mean luma
    within 0.01 but forge-close's cold shot, 0.80 brighter (147.16 against 146.35 and 146.36), its exposure still
    settling from forge-rise's darker view, with no pixel past 24/255.
Why: no view's cold shot is further from its 2 + 4 s shots than they are from each other by more than one pixel at
quarter size (town-centre's holy-cross: 0.0008 % against its own 0.0000 %), on the river level and the wooded one,
far inside D121.1's 0.1 %. Coverage: 22 of the 102 region views, 2 of 11 levels; the others (hempstead's 14,
nursery-lane's among them) are not measured. Saves about 102 region shots x ~5.4 s: ~9 of a full's 12.6 shot minutes.
Rejected: keeping 2 + 4 s (it buys nothing these measurements can see); 0.5 + 1 s for exposure (forge-close's 0.8
luma is under settle_report's LUMA_DELTA 1.0 and invisible to the diff, and a check shoots its views in the same order
every run, so its exposure meets the same cut each time).
Consequences: the first -Full at the new settle cannot isolate D136.1. It diffs every region view against
baseline-full, shot at 2 + 4 s in another session (8c759dc's), and carries every change drawn since; between
sessions on the same bytes region views already differ by median 0.29 %, max 0.60 % (town-centre against the
b1741ff full, #128); world-level camera views by 0.14-0.63 % between sparse and dense sessions (32-budletts-join's
afters, #128); and region views up to 1.22 % in 8c759dc's full (manor-primary-school; ridgewood-stream 1.02 %).
D136.1's evidence is the two experiments above, not that diff; a region view flagged then is read against its own pair and those numbers before blaming D136.1, and a one-off mean
luma step of up to ~0.8 on a view like forge-close is expected. After it the baselines are 0.5 + 0.5 s too.

## D142.1: A strip of one paved piece along another joins it: what an opening by a 10 cm disc takes, moved in the rules' areas, cut 10 m past the region's edge

2026-12-11. #142, the town lane; before the textures lane gives each piece of `Streets.paved_by` its own material
(#127 step 2). Review rv142 (PASS-WITH-NOTES, notes fixed).

**Context.** D127.2 point 3 moved only whole parts narrower than 10 cm (2 x area / outline). A strip that is the neck,
fin or tapering tip of a larger part stayed. Review rv127 counted 86 of them, 46.6 m long, 5 mm to 10 cm wide. The
longest was 2.36 m x 25 mm of flags at new-town 547573/120698. Each would be a hairline of the wrong material once the
pieces differ. (rv127 also read a 4.3 cm gap in the drawn top at ringles-cross 548349/122052. rv142 showed it to be a
T-junction whose two open edges' ends lie 42 mm apart at one height: main draws no gap there.)

**Decision.**
1. **What is a stray (`streets._strays`).** Two kinds:
   - a whole part of 2 x area / outline under SLIVER_M (10 cm), as before;
   - each part of at least STRIP_M2 (1e-4 m^2) that an opening by a disc SLIVER_M across takes from a larger part.
2. **Where it goes.** To the piece whose body (what the opening keeps) its outline runs along most. `_along` reads
   this every 5 mm, within 1e-6 m. It moves only if that body is another piece's, and only if it runs along it
   STRIP_SHARE (1.5) times as far as along its own body. So:
   - a corner of one piece poking into another stays square at 70 deg or blunter (a 90 deg corner runs 1.27 times
     as far along the other piece as along its own);
   - a tip along one other piece goes when sharper than about 28 deg;
   - a neck of `paved` itself, its outline on both sides, stays.

   A whole part beside no body goes to the piece it shares the most outline with, as D127.2 had it. One beside no
   other piece stays.
3. **A disc, not a mitred square.** A mitre puts a tapering tip back: it reaches 5 x 5 cm past the eroded tip
   (ringles-cross 548349/122052, a footway's tip round a dirt path's end).
4. **Moved in the rules' areas, not the pieces (`_relabel`).** Each part is grown 2 mm and cut on the 1 mm grid. It is
   added to the area of the piece it joins and taken from the others. The pieces are then cut from `paved` again, as
   in D127.2. Moving the pieces themselves by union and difference left float-noise slivers along shared edges: a
   moved strip stayed a separate polygon of its new piece, was a strip again, and went back and forth.
5. **At most STRIP_PASSES (3) passes.** A strip given away can leave a strip of the piece it joins. On the 11 regions
   the first pass moves everything and the second finds nothing.
6. **The body is grown 10 um** before the strips are cut from a part. The opening's edges stray from the part's own
   by float noise. That left a strip with a hair-thin tail metres along its body (town-centre 547250/121161), and the
   tail read as running along it.
7. **Cut and tidied PIECES_REACH_M (10 m) past the region's edge, then clipped** (`paved_by(..., clip=bbox)`). Both
   regions at a seam then decide a strip across it alike (D22). Clipped first, as D127.2 did, a piece edge crossing a
   seam at a shallow angle leaves each region a sliver against the seam, and each gives its own away: the seam test
   fails on D127.2's code too. On today's 11 regions the seams' pieces match either way. A strip over about 10 m long
   across a seam, whose neighbours change along it, could still be decided differently (none today).

**Consequences.** Measured on the captured street inputs (all 11 regions) and on five regions built, against main.
- **Strips.** rv127's measure: 86 strips, 46.6 m -> 5 strips, 1.42 m. rv142's finer measure: 88 strips, 41.5 m ->
  5 strips, 1.06 m. None left runs 0.5 m along another piece (30 did). The 5 left are 28-40 deg tips against
  `paved`'s outline, 0.19-0.35 m long.
- **What moved.** 90 places changed piece, 1.67 m^2. Seen at 1e-6 m^2, 84 places (1.72 m^2), 35 of them over 3 m
  across: there the 1 mm grid pivots a shared edge by 0.01-0.16 mm over up to 17 m.
- **The partition.** Error at most 1.9e-8 m^2, no overlap. The pieces on every seam match.
- **Time.** paved_by takes 7.7 s -> 13-15 s over the 11 regions.
- **Drawn.** Tarmac is identical face for face, and skirts identical both ways. Paving plan area changes by
  -0.006 m^2 a region.
  - The pieces' new edges add vertices. earcut fans long thin triangles from them and `sliver_free` drops them, so
    sub-mm slits in the top grow from 778 to 825 (1,537 -> 1,590 m) in the five regions rv142 built. Every slit in
    either build averages under 1.03 mm wide. Main has the same kind by the thousand: a meshing matter (#143's
    `_top`), not this rule's.
  - A kerb line bends 10.3 mm at town-centre 547229.84/121130.96, where a new vertex splits a 1.86 m outline edge,
    and 5.4 mm at ridgewood 548126/119399.

**Alternatives.**
- **A mitred opening** (the issue's suggestion): kept ringles-cross's tip (point 3).
- **Moving the pieces' parts by union and difference:** float noise (point 4).
- **Deciding a strip against the other pieces, not their bodies:** a strip beside another piece's strip went back and
  forth.
- **No ratio (STRIP_SHARE 1):** rounds off every square corner of one piece in another (5 cm radius).
- **Growing the moved parts more (5 mm to 2 cm), or only past `paved`, or snapping them to the rules' vertices:**
  none left fewer piece vertices under 2 mm apart (418-449, against 350 on main).
## D127.3: The paving is drawn by its pieces: footway asphalt, 450 mm concrete flags, an unsealed path; kerbs are drawn precast units, their UVs along the rim
2026-12-11. #127 step 2, the textures lane's part, on town's `Streets.paved_by` (D127.2: the split and its rules are
town's). Each piece of the paved surface and each skirt takes a material from town's two tables
(`streets.PAVED_MATERIALS`, `SKIRT_MATERIALS`):
- `footway`: a finer photographed asphalt (ambientCG Asphalt031, 3-7 mm chippings drawn at 1 m), flattened, its mean
  (92, 92, 90) sRGB, a little lighter than the road's (no traffic, finer aggregate); worn per vertex as the tarmac is
  (`ground.footway_colours`: 1 down to 0.76, FOOTWAY_VARY 0.12) in patches of its own (another seed: a road's repair
  stops at its kerb). Footbridge decks (`meshes.ROAD_MATERIAL["footway"]`) take it too, as their approaches.
- `paving`: concrete flags (Poly Haven concrete_pavement_02, 6 x 6 flags a photograph, drawn at 2.7 m: 450 mm flags,
  BS 7263's; at its own 1.8 m they read as setts), half their colour pulled to the target's hue (the photograph's
  flags are pink to buff), their tones flattened (left whole, the 36 tones drew a checkerboard every 2.7 m). The front
  steps' solids (buildings.glb's `paving`: treads, risers and sides) and bridge structure take the same flags.
- `path`: compacted gravel and earth (Poly Haven gravel_ground_01 at its own 3 m), flattened to about 0.16 m (its dirt
  patches drew arcs every 3 m from the air), its mean (126, 110, 84). Not worn.
- Skirts: `kerb` under footway and flags on both sides (a carriageway's kerb, and at the pavement's back an edging of
  the same precast units); `path` under a path on both sides (earth, while it stands 15 cm proud until #134 lays it
  flush).
- The kerb is drawn (`textures._kerb`, in the flags' photographic company as the ridge caps are in their covering's),
  so its units, joints, arris and foot sit where kerb_uv puts the rim's run and its top: precast units 915 mm long
  (BS 7263's), 4 a tile each its own tone, an 8 mm joint at each unit's start, the 15 mm arris along the top worn pale,
  the face to 0.12 m (streets.KERB_M, the kerb's height over the road) and a darker foot where grit and water lie (the
  gutter D127.1 left to the kerb); normal, roughness and occlusion maps.
- Every skirt's UVs (`textures.kerb_uv`, in town's `_skirt`, so the carriageway's and landmarks' too): u metres along
  its rim chain from where the chain starts, v metres down from its top, to KERB_V_M (0.3 m: one tile; a deeper
  skirt's foot is the tile's last row). A chain starts where the skirt's vertices split (a turn of more than 60
  degrees, other than one rim edge in and one out) and, on a closed rim with no split, at the vertex where it turns
  least (`textures.rim_starts`; among equal turns its first by x, then y), so u never wraps round, and the split
  (each quad there keeps its own normal) breaks the shading by that turn alone: none where the rim runs straight on,
  as it does wherever the outline crosses a terrain triangle's edge.
- A texture axis that never leaves one tile (`textures.ONE_TILE`: the kerb's v, the ridge caps' v, the platform
  edge's u and wall's v) is clamped in the glb (`glb.wrap`, wrapS/wrapT CLAMP_TO_EDGE; Unreal's TilingMethod 1), so a
  filter or a mip never blends the tile's two ends: repeated, every kerb's top line took its foot's dark at mips 3-4
  (luma 130-145 against the arris's 157-160, the reviewer's kerbimg.py).
Why: the paving was one procedural 600 mm slab texture on a 1.8 m tile, and its skirts `(x + y, z)` in metres, the
same slabs stood on end: every footway in the town was a grid of pale slabs, every path through a wood was kerbed
flags, and the kerb read as slabs sliced at random lengths. UK residential footways are asphalt with a precast
concrete kerb; flags are a shopping street's; country paths are earth and gravel.
Measured (the gate build on aab1252 + this, 11 regions, 8.9 min; `wip-textures-s10/sum127.py`, `uv127.py`): the tops
by material equal the pieces (paved_m2): footway 245,477.6 m^2 = 245,132.7 + 344.9 of footbridge decks, flags
9,060.8 (9,060.9), path 52,914.4 (52,914.8). Skirts: kerb 51,946 m^2 along about 195 km, path 13,989 m^2 along 52 km.
Of 1,291,810 skirt triangles (kerb, path, tarmac) none has u off its top's run or v off its depth by over 1 mm (one
near-vertical path top in budletts, planar, is not a skirt); u reaches 514 tiles (contract 8192). roads.glb 114.4 ->
153.0 MB over the 11 (+33.8 %: four 1K materials a region), buildings.glb 240.2 -> 252.0 MB (+4.9 %), against
73a3168's build. Review PASS-WITH-NOTES twice (44 of 44 mutants killed); town's review PASS.
Rejected:
- the skirt's material from its piece (`edge` skirts as the top): a footway's back would be asphalt standing 15 cm on
  end; a UK footway has a precast edging there, like the kerb;
- 300 mm flags (the photograph's own scale): read as setts from eye level;
- one seed for the footway's and the road's wear: a patch of new surface ran over the kerb onto the footway;
- a closed rim's start at its first vertex by x: the split's shading break fell on whatever turn was there, up to
  19.6 degrees on a tarmac skirt (review); at its sharpest turn: the largest break on the ring;
- half a texel of v in from the kerb's top in place of the clamp: it helps the finest mip only.
Known: planar UVs in each region's local metres put the 3 m path and the 2.7 m flags out of phase at most seams (the
footway's 1 m and the tarmac's 2 m are in phase at all 20), and a kerb's u starts again at a region's edge (median
0.84 m off across N 122000): a seam may show a texture step or a short kerb unit. A step's risers take the flags with
v in metres above the datum, so a flag joint crosses about one riser in three. Every footbridge deck is footway
asphalt whatever its way's surface, so a gravel path's footbridge turns asphalt at the deck (town's review, #127
comment 7610919757). Step 3 (the flags laid along the kerb) revisits the flags' UVs.
Consequences: every region's roads.glb (new materials M_footway, M_path, M_kerb) and buildings.glb (flags on a 2.7 m
tile; the ridge caps' v clamped) change, and town-centre's rail.glb (the platform's clamps); three sets in
data/cache/textures (every worktree's regions rebuild). Readers of `M_paving` as the pavement read every piece's top
(five tests; `unreal/Scripts/pick_cameras.py` is the unreal lane's). UNVERIFIED in Unreal: cameras
`world-builder/cameras/127-paving.json`.

## D108.9: A check's call names its launch time; check.py first; one waiter; mutate.py copies unreal/ code
2026-12-11. #108. The retro of coordinator session 2 promoted the lessons seen twice or more that day into the lane
agents' common block (`world-builder/lane_agents_common.md`, rewritten into `.claude/agents/<lane>-lane.md` by
`lane_agents.py`), the coordinate skill and `world-builder/mutate.py`:
- **A check's call names its launch time,** and from it lanes start nothing heavy that would still be running (a
  build over `--jobs 1`, a full pytest, a preview build, Blender). "No full pytest until the editor exits" let town's
  pytest (started 01:41) and textures' preview build (03:24) run through the 01:50 and 03:32 quicks' pipeline steps
  (11.2 min against 7.7; town-centre 741 s against 428), as buildings' build did on 2026-12-10.
- **`check.py` first, after every rebase and before any pytest:** decisions.md's union merge doubled an edited
  decision twice (D32.1, D59.2), and a lane file over its line limit failed a 6.8-min pytest that check.py fails in 1 s.
- **One background waiter and Monitor:** textures stacked 8 then 3 waiters, unreal restarted one.
- **No Windows path through `sed`** (nor heredocs): sed erased paths in a reviewer brief.
- **Baselines:** a build made before your last rebase is not your base (check its code hash); the unreal lane's
  post-check build is a ready baseline when its hash matches (saved buildings ~11 min); measure with every rule on
  (town #127's review round 1 FAILed on overlaps its design numbers, made without one rule, missed); previews from
  an archive copy, never the worktree a gate needs (textures lost 14 min).
- **`mutate.py` copies `unreal/Scripts` and `unreal/Content/Python`,** and a mutant path starting `unreal/` is the
  copy's: the unreal lane staged that copy by hand in sessions 16 and 17 (~5 min each). `--work` may name an existing
  folder (buildings hit FileExistsError).
- **The coordinate skill:** a queue turn taken just before a -Full is held for its length (town: 60 min); fold short
  experiments into a check's slot; owner answers are read by text (every lane posts as the owner's account).
Why: each cost two or more lanes time on 2026-12-11 (numbers in world-builder/memory/retros.md).
Rejected: a lock file that lanes poll before heavy jobs (the editor already is one; the gap was the minutes before
it starts, which a named launch time closes with no new mechanism).
Consequences: agent files changed at this pause, after the lanes stopped (D108.8).

## D108.10: Docs-only pushes gate in seconds; the daily -Full at a pause; lane-to-lane questions on the shared issue
2026-12-13. #108. The owner approved proposals 1, 3 and 4 of the 2026-12-10 and 2026-12-11 retros
(`world-builder/memory/retros.md`); 2 (--jobs 2 under a check) and 5 (render_glb.py's camera guard) stay open.
- **A docs-only push** (every changed file a `.md`) runs `check.py`, then `VUCKFIELD_TEST_BUILD=0 python -m pytest -q
  tests/test_pipeline.py tests/test_inputs.py` in `pipeline/` (seconds), and never rebuilds. CI (`.github/workflows/
  ci.yml`) runs the full suite on every push, so a docs push that breaks a test still shows within minutes. Edits:
  CLAUDE.md "Checks" item 1, the handoff skill step 4, the common block, the unreal lane's head.
- **The daily -Full is called at a pause** (a session's end, or first thing before the lanes start building), not
  mid-day. Edit: the coordinate skill's "Schedule the PC".
- **A question to another lane goes on the shared issue as a comment;** each brief lists "issues to watch", and a lane
  reads their new comments (`gh issue view <n> --comments`) before each step and answers there. The coordinator relays
  by hand only what has no issue, or an answer a lane has not picked up by its next report. Edits: the common block,
  the coordinate skill's brief template and relay section.
Why: on 2026-12-11 ten docs-only gates ran the full suite with building off (12-20 min each, ~120 lane-minutes); a
mid-day -Full on 2026-12-10 held the lanes off heavy work for ~100 lane-minutes; #127's paving interface took four
relays by hand through the coordinator.
Rejected: no local gate for docs pushes (check.py catches the union-merge and line-limit faults in 1 s, and the two
quick files catch a broken region or input in seconds); a lane-to-lane message channel (the issue already holds the
question, the answer and its history for the next session).
Consequences: agent files regenerated while the lanes run; the running lanes were told by message at 12:50 (D108.8's
"change agent files at a pause" bends here because the change only shortens a gate and adds a habit).

## D108.11: Look first, quick tier before review, report through SubagentHandback (the 2026-12-13 retro's promotions)
2026-12-13. #108. The coordinator's pause retro (session 3, `world-builder/memory/retros.md`) promoted the lessons
seen twice (D108.4; lessons.md Promoted 15-19). No new tool or agent.
- **Look first:** a visual change's drawn object is rendered from the distances it is seen at (render_glb in a GPU
  slot, or a CPU render in scratch) before its tests are written or a review is asked. Edit: the common block.
- **Quick tier before review:** check.py and the quick tier on the change as it will land (fixture refreshed, a
  `sources.md` row for new data, new cache files in a copy's own cache). Edit: the common block.
- **Measure a planned input before coding a rule on it.** Edit: the common block's baseline line.
- **Never `gh issue comment --edit-last`** (one shared GitHub user); `gh issue view` takes `--comments` or `--json`.
  Edit: the common block.
- **Reports through SubagentHandback;** a waiting lane reports STATUS waiting; a lane says when its reviewer is still
  running. The coordinator saves and relays a reviewer's verdict that reaches it, and names every ack or review a
  fresh lane owes on an issue in its brief. Edits: the common block, the coordinate skill's relay section.
- **Launch times:** lanes confirm nothing heavy will run past a named launch. Edits: the common block, the coordinate
  skill.
- Also: textures owns `flags.py` and `markings.py` (on town's surfaces, town reviews), as it asked (lane_agents.py);
  the docs-only gate's time is ~70-90 s, not "seconds" (CLAUDE.md, the common block): `test_textures_tile_seamlessly`
  is 54 s of it.
Why: on 2026-12-13 looks found after tests and review cost textures ~2 h (#158) and town ~38 min (#143); a fixture
and a seam test failed two reviews (#157, #158) that the quick tier would have caught first; town's speed-from-fall
rule was built 25 min before measuring showed noise (and 2026-12-09); `--edit-last` overwrote another lane's comment;
town s24's report never arrived (plain text); three reviewers reported to the coordinator after their lane stopped;
heavy jobs ran into a check's launch twice more (five in all).
Rejected: a coordinator-side watcher for reviewer reports (the harness already delivers them; the gap is relaying
them, now a rule); deselecting `test_textures_tile_seamlessly` from the docs gate without the owner (it changes the
gate CLAUDE.md sets: proposed instead).
Consequences: agent files regenerated at the pause, with no lane running but the unreal lane's resumed session (a
resumed agent keeps its type).

## D108.12: A shorter docs gate, builds beside a check's Unreal step, a game lane at M7, render_glb's camera frame
2026-12-14. #108. The owner approved the 2026-12-13 retro's four proposals (`world-builder/memory/retros.md`).
- **Docs gate:** a docs-only push deselects `tests/test_pipeline.py::test_textures_tile_seamlessly` (54 s of ~78: a
  docs push cannot change a texture; CI runs it on every push). ~25 s. Edits: CLAUDE.md "Checks" item 1, the handoff
  skill step 4, the common block.
- **Beside a check's Unreal step** (levels, shots, walks: mostly GPU), lanes may build at `--jobs 2` and run the full
  pytest; in its pipeline step and in an experiment, still light work only; never Blender while the editor runs.
  `build_headless.ps1` records the step with `pushq.py check pipeline|unreal|end` (in the common git directory, as
  the push queue); `pushq.py status` prints it with what may run. A trial: the next -Full's Unreal step is compared
  with 2b2437b's 35.6 min (9.6 + 4.0 + 0.1 + 21.9) and the rule dropped if it grows 10 % or more. Edits: pushq.py,
  the common block's "Shared PC", the coordinate skill's "CPU"; build_headless.ps1 by the unreal lane.
- **A fifth lane, `game`, when M7 (drive, #160) starts:** the vehicle, the player, PCG and later the game itself;
  `unreal` keeps the importer, materials and the checks. The one-editor rule still serialises their Unreal runs,
  given in slots like Blender's. Until then the unreal lane carries the player (#168's overlay and fast travel).
  Edit: roadmap M7; the lane itself (new_lane.ps1, lane_agents.py, STATE.md, CLAUDE.md's "Four lanes") at the pause
  before M7's first step.
- **render_glb's camera frame:** `--camera` with several `--region`s is refused unless the frame is named (the
  tool's choice of flag), since it is read in the first region's level frame and two lanes rendered 600 m off with
  world-level strings (2026-12-10/11). Edit: `pipeline/tools/render_glb.py`, by the buildings lane.
Why: ~20 docs pushes a day at 54 s (~18 lane-minutes); a -Full held lane gates at --jobs 1 for its whole length
(2026-12-10: buildings ~75 min, town ~25) though its last ~36 min are mostly GPU; the unreal lane ran 5 sessions on
2026-12-13 and was every lane's last dependency; the render_glb slip twice.
Rejected: a tool of its own for the check's step (pushq.py already holds shared PC state in the common git dir);
`--jobs 2` from the check's start (its pipeline step is CPU-bound: 11.2 min against 7.7 with lanes building).
Consequences: lane agent files regenerated now, at the pause; lanes' own files quote the old gate time until their
next handoff.

## D108.13: Lessons seen twice on 2026-12-13/14 promoted; only the push turn's holder builds at --jobs 2 beside a check
2026-12-14. #108. The coordinator's pause retro (coordinator session 3b; `world-builder/memory/retros.md`), under
D108.4's rule that a lesson seen twice is promoted.
- **Beside a check's Unreal step only the push turn's holder** may build at `--jobs 2` and run the full pytest;
  every other lane builds at `--jobs 1` with targeted tests (narrows D108.12). Two lanes at `--jobs 2` in the 06:20
  -Quick's Unreal step held the CPU at 100 %. `pushq.py status` says so (c66e3d2), and a check step's record goes
  stale by pid or age (95f1df1, 4a529f4, with `pipeline/tests/test_pushq.py`). D108.12's trial moves to the next
  session's opening check: a full at a pause, lanes parked, measures no load.
- **The common block** (`world-builder/lane_agents_common.md`, regenerated into the four lane agents): a `#` subject
  and `core.commentChar`; the pipeline gate's full pytest never with `VUCKFIELD_TEST_BUILD=0`, an archive copy's
  pytest always with it; a change that reaches every region built and tested on all 11 before review; squash a WIP
  branch before its last rebase, onto a named sha; a reviewer inherits the launch time; claim a decision ID on a
  shared issue and grep its WIP branches.
- **The coordinate skill:** read a background gate's summary line in its own step before pushing, and test new
  framework logic in the same push; a lane or reviewer "waiting on its own background work" needs no message; warn
  15 min before a launch; the CPU rule above.
- **lessons.md Promoted:** 6, 10, 12 and 19 extended; 20-23 added.
Why: each of these cost time twice or more on 2026-12-13/14: three dropped `#` subjects; two gates run with the wrong
`VUCKFIELD_TEST_BUILD`; three reviews failed on regions the author had not built; two doubled decision headings and
two doubled decision IDs (~40 min between them); seven heavy jobs into a check's launch; the coordinator's own push of
a red gate and three needless messages to waiting lanes.
Rejected: a check.py rule for `#` subjects (the commit is already made when check.py runs); making `decisions.py next`
read WIP branches (they are many and stale; a claim on the issue is cheaper); tools that refuse heavy work near a
launch (proposed to the owner in the retro instead: it changes the build tool and conftest).
Consequences: lane agent files regenerated at this pause; lanes see the rules from their next session.

## D108.14: D108.12's builds beside a check kept; lessons seen twice on 2026-12-15 promoted
2026-12-15. #108. The coordinator's pause retro (coordinator session 4; `world-builder/memory/retros.md`), under
D108.4's rule that a lesson seen twice is promoted.
- **D108.12 kept.** The opening -Full on 7f5a5d2 ran with town's whole #174 gate inside its Unreal step (build at
  `--jobs 2` 17.0 min, full pytest 19.9) and buildings and textures at `--jobs 1`: the Unreal step took 42.8 min
  against 39.4 and 39.7 clean (5a70592, 125c37f), under the 43.3-min line. The load cost only levels + world (15.2
  against 12.3-13.0 min); shots and walks did not move. Recorded on #108.
- **Before `pushq.py join`, a lane counts its gate** (build ~14 min + full pytest ~20) back from any named launch;
  if it cannot end before it, the holder builds before the launch and runs its pytest in the check's Unreal step,
  or joins after. The coordinator re-times a check only when it must carry that push. With the other lanes paused,
  the unreal lane launches when its own push lands.
- **The common block:** a tool a lane file names on a pushed `wip/<lane>-s<n>-scripts` branch or in the repo; a new
  built test run to its end on the change's build and failing on main's at the defect's assert; a threshold read at
  a surface's own vertices, not on a grid; an archive copy that runs pytest is the whole tree; hand off past ~250k
  tokens; D108.12 marked kept.
- **The reviewer agent:** findings for a grid-read threshold, an unrun or early-failing built test, an engine
  setting or read-back not settled in the installed editor, a measure on the thing itself where a rule reads a
  neighbour; the whole tree and `VUCKFIELD_TEST_BUILD=0` in an archive copy; a named launch binds the reviewer.
- **The coordinate skill:** the queue-near-a-launch rule above; check a relayed claim against its file; under load
  read `pushq.py status`, not `tasklist`; the brief's tools and ~250k lines.
- **lessons.md Promoted:** 12 and 21 extended; 24-27 added.
Why: each cost time twice or more: grid-read thresholds (#55 on 2026-12-08, D157.6's review FAIL, ~60 min); engine
settings taken from text or source (#176's deprecated key, #159 (b)'s UV index: two FAILs, a slice landed a session
late); built tests that failed on main before reaching the defect (#177: ~50 min and a FAIL; #156 on 12-14); archive
copies without `unreal/` (town, textures: a 20-min rerun); tools lost with cleaned scratchpads (buildings, unreal);
two turns taken just before a named launch re-timed a -Quick twice (unreal idle ~60 min); six of nine sessions past
~250k tokens, two compacted.
Rejected: a `pushq.py check shots` step so lanes build only once the world is imported (the unreal lane's
suggestion): it would save a check ~2.9 min and hold each queued lane ~15 min of the Unreal step; an archive-copy
tool (one rule, `git archive <sha>` of the whole tree, is enough); text for rules that text has not held (heredocs
and `sed -i` for code in four sessions running, stacked waiters, a scratch pytest without `VUCKFIELD_TEST_BUILD=0`):
proposed to the owner as harness hooks instead.
Consequences: lane agent files regenerated at this pause; lanes see the rules from their next session.

## D147.1: Flags by a shop's trade tagged on its building way, and over a short sealed stretch between two shops' flags
2026-12-13. #147, the town lane. Amends D127.2 rule 2. Review rv147: PASS-WITH-NOTES, notes fixed.

**Context.**
- **Seen.** The -Full on 18ef948 (pair `142-strips-18ef948\02_town-centre-high-street-flags.jpg`) showed the pavement
  before 188-196 High Street (town-centre 547333/121378) in asphalt. It ran between flags north and south of it and
  across the road.
  - It was already `footway` under D127.2. It showed as flags before only because every piece was drawn in `paving`
    until D127.3.
  - D142.1 moved 0.42 m^2 in a 70 m box round it.
- **The cause.** D127.2's shops (plan's frontages, `meshes.is_shop`) do not read a business tagged on the building way.
  - A shop point inside a building counts. The same amenity on the way does not.
  - Town-centre has 36 such buildings within its reach, nearly all on the High Street: Greggs, Domino's, Nationwide,
    PizzaExpress, The Grill (188)...
  - A row tagged as nothing between two shops (190, 194-196: `building=yes` and an address) lies more than SHOP_REACH_M
    from any shop.

**Decision** (`streets.py` only):
1. **`plan` passes `paved_by` its frontages plus every building whose own way carries an amenity of
   `osm.SHOP_AMENITIES`.** That is the set a shop point is read by. The building must have windows
   (`meshes.has_windows`) and lie within reach (REACH_M, so a neighbour's trade near the seam counts too).
   - Only the flags read them. The frontage gap is paved only as for any other building, because the fills shape the
     ground.
   - Shopfronts and `is_shop` belong to the buildings lane: #148.
2. **`_flag_gaps`:** a part of the bands and fills as drawn (`banded` ∩ `paved`, on the 1 mm grid), out of the shops'
   reach, is flags when all three hold:
   - it meets the flags at two places or more, each at least FLAGS_MEET_M (0.5 m) of its outline;
   - it is shorter than FLAGS_GAP_M (35 m) as half its outline;
   - it neither touches nor crosses the region's edge.

   It comes after rule 2 and before rule 3, so a tagged footway's surface (rule 1) still wins.
3. **The meeting places** are the part's outline shared with the flags, read exactly (both are cut on one grid) and
   merged into one line per place. GEOS hands an L round a corner back in two lines where the part's ring starts at
   the corner. Without the merge, west-park's Bell Lane read one end as two meetings (12.8 m^2).
4. **Measured as drawn.** `plan`'s frontage fill (a closing) spills into the carriageway, which `paved` cuts away
   later. Judged with the spill, the stretch at 190 High Street read 46 m long, not its drawn 28 m.
5. **A stretch at the region's edge stays sealed (D22).** Each region cuts its pieces PIECES_REACH_M past its edge.
   One region may see a stretch across the seam whole while its neighbour sees it cut, and the two would then decide it
   differently. Both see it touch or cross the seam.

Why 35 m: across the 11 regions, the sealed stretches that meet flags at both ends measure 7.1-28.1 m as half their
outline, then none until 43.5 m. Those from 43.5 m up are a block or more of other buildings (six in town-centre, such
as 547292/121228 and 547304/120781).

Rejected:
- **`office=*` and `craft=*` too.** Offices add 16 in town-centre, mostly estate agents between shops, which the gaps
  cover anyway. They would also add an industrial estate's offices on Bell Lane (west-park, +41 m^2). Crafts there are
  workshops.
- **Making `is_shop` read the way's amenity.** It is the buildings lane's (#148). It also moves the frontage fills, and
  the ground near such buildings off main roads.
- **A closing of the shops' reach.** A gap 20 m wide between two reaches, across a 12 m street from a third, needs a
  disc of over 10 m to close, and that would also fill concave corners off the pavement.
- **A row rule** (an attached row of main-road frontages with one shop is all flags). It would flag a whole terrace for
  its corner shop.
- **Deciding a seam stretch on a wider reach.** Each region's inputs (bands, shops) end REACH_M (30 m) past its edge,
  and a 35 m stretch with its shops' 8 m reach can lie beyond that.
- **Requiring the two meeting places to be far apart.** rv147 N7: a stretch meeting flags twice at one end (across the
  band and along a fill) is filled. No filled stretch in the data is like this: their meeting places' centres lie
  3.6-20.6 m apart.

Consequences. Measured on the 11 regions' captured street inputs, and on the gate build against main's (the unreal
lane's 18ef948 build, same pipeline code; rv147):
- **Pieces.** Only footway -> flags, 1,797.1 m^2 in all:

  | Region | Flags (m^2) | Gained |
  |---|---|---|
  | town-centre | 7,634 -> 9,007 | +1,373 |
  | nursery-lane | | +144 |
  | new-town | | +112 |
  | budletts | | +76 |
  | ringles-cross | | +63 |
  | west-park | | +30 |

  - Of that, the trades give 1,282 m^2 and the gaps 514.
  - Forge-rise, harlands, hempstead, new-barn-lane and ridgewood are unchanged.
  - The partition error is at most 1.4e-8 m^2, and the pieces match on every seam.
- **Drawn.** Only `roads.glb` changes, in those six regions. The flags drawn gained equal the pieces' change (within
  0.04 m^2). The paved tops' total, every skirt and the tarmac are as main's, and every other glb is byte for byte
  the same.
  - The exception is town-centre's `buildings.glb`: float noise, up to 1.2e-15 in UVs, through `steps.DrawnGround`
    reading the re-cut tops.
  - Re-cutting adds 12 sub-mm slits in town-centre and removes 10 (#145's family).
  - The largest flags UV is 33.0.
- **A lone business on a way now gets the flags a shop point gets.** A pub mapped as a point already had them.
  - The Highlands: nursery-lane, 143.7 m^2 round its corner.
  - Ringles Cross: 62.6.
  - The Five Ash Down post office: 75.9.
  - The Alma: 92.3 in new-town, 58.1 in town-centre, 42.3 of it across the street.
  - The Golden Dragon takeaway at the end of a terrace: 149.7, 45.0 of it across a 5.5 m side street.
- **Lengthwise splits.** Where a new trade's reach runs along a pavement, part of its width is flags (rule 2's
  geometry). There are three new ones: Star of Bengal 30 m, Golden Dragon 29 m, Kams Fish Bar 23 m. Main has 51 such
  runs over 4 m (695 m); #150.
- **The seam.** Framfield Road's 23 m stretch across the new-town / town-centre seam (547602/120699) stays sealed between
  flags (point 5).
- **Mutants.** 20 of 20 killed: the lane's 15 and rv147's 5 survivors after the rotated, path, tagged-surface and
  seam-trade tests.
  - These survive and do not change today's data: `crosses` for `intersects`, FLAGS_GAP_M ± 0.1 (the test brackets
    ± 0.2), and the outline without its holes.
- **UNVERIFIED in Unreal.** Cameras: `world-builder/cameras/147-high-street-flags.json`. The Blender preview of the
  -Full's view (`previews\147\after\pairs\`) shows flags before 188-196.

## D97.1: No pavement band is drawn on a kept stretch where a bank stands on it; the shaping keeps its inputs
2026-12-13. #97, the town lane. Extends D78 to a stretch kept by hand. Review rv97: PASS-WITH-NOTES, notes fixed
or recorded below.

**Context.**
- **Seen.** On Framfield Road (hempstead 547903/120761, across the seam at E 547900), the terrace 167-181
  (w459236798, w459236801) stands 2.5-3 m above the road, its front wall about a metre behind the north band.
- **The ground.** The 1 m DTM climbs 1.13 m across the band (median over 32 points; over 1 m at 84 %; 1.83 m the
  most), at 40-55 deg near the houses: a wall or a steep bank.
- **What the 2 m grid drew.** The band is held near kerb level, and the bank covered its back half in a sawtooth with
  a V under the red door. Paving more than 0.1 m under the drawn ground, within 3 m of the stretch:
  - hempstead: 29.3 m^2, up to 1.25 m deep;
  - town-centre: 10.6 m^2, up to 0.53 m deep.

**Decision** (`region.py`, `streets.py`, `build.py`, `regions/hempstead.json`).
1. **A region's JSON keeps `no_pavement`:** stretches where no pavement band is drawn.
   - Each entry has `road`, `ways` (OSM ids), `kerb` (a line along the edge of the carriageway, the band on its
     left) and `why`.
   - `Region` checks each entry, and that its middle point lies in the region's box (as `road_floors` does).
2. **Hempstead keeps one stretch:** the north side of way 106624555, 32 m, from E 547883/120748 to E 547913/120761.
   - **East end:** where the burial ends.
   - **West end:** it runs on past the burial (which ends at E 547891) along the DTM's bank, which still climbs 0.9 to
     1.5 m there. A strip ending at E 547890 left its new ramp under the ground: 1.66 m^2, up to 0.35 m deep (the
     review's note 1).
3. **`streets.kept_strips`** gives each kerb line's strip, cut square at its ends: from KEPT_IN_M (0.5 m) inside the
   kerb out to KEPT_OUT_M (the band, FRONTAGE_GAP_M and NO_ROOM_MARGIN_M: 6.5 m).
   - `build.py` reads the strips of the region and of every region within KEPT_NEARBY_M (60 m), so both sides of a
     seam drop the same band (D22, D77's lesson).
   - inputs.REACH_M (250 m) covers that, so `build changed` rebuilds them when an entry changes.
4. **`plan` cuts the strips out of what is drawn, as it cuts D78's no-room strips.**
   - No band is drawn on them, nor a frontage gap paved up to one. The fills are worked out from the drawn bands. A
     house that fronted only the dropped band fronts no pavement.
   - **The shaping's inputs are unchanged:** `paved_near`, `roads_near`, `kerbed_near` and `Streets.no_room`. The
     levelling's cut hold of D85 is not taken.
   - The cut's ends are band ends (#89), so the band ramps down to the road at each end, and the grading behind a
     ramp reads it.

**Rejected.**
- **A retaining edge:** a wall face along the band's back edge, with the terrain behind it at the house level.
  - It needs a breakline in `TerrainSurface` and `terrain_mesh` (shared meshes.py), two heights along it, and their
    seams. That is several sessions.
  - It may still come with buildings' #94 (doors facing a bank).
- **A rule on the ground, in every build:** no band where the ground climbs over 1 m within it.
  - On the as-was grid it is false on hillsides, where the levelling cuts the ground down to the band.
  - On the shaped ground it is circular: the band ends and the grading read the band.
  - Either way, each region reads its own DTM near a seam (D77's lesson).
- **Making the strip a no-room strip** (`Streets.no_room`, the levelling's hold): the ground would move. That is
  mutant K2, killed.
- **A local second pass**, to keep town-centre's outlines away from the strip bit-identical:
  - Cutting only the bands that meet the strip changes nothing (tried; the review too): the drift comes from
    `surfaced` running again.
  - A splice of the two passes, clipped round the strip, would move the drift to the splice's edge.

**Consequences** (main at f923385 against the change; every region rebuilt; the review's
`scratchpad\rv97`; `scratchpad\town-s22` glbdiff97.py, cmp97.py, west97.py).
- **Paving drawn:**
  - hempstead footway 23,389 -> 23,336 m^2;
  - town-centre footway 61,354 -> 61,276 m^2;
  - flags and paths as before.
- **Under the ground near the stretch:** 0 m^2 in both regions (`test_no_paving_lies_under_the_ground_at_a_kept_stretch`).
  The road's edge meets the ground within 0.01-0.03 m all along it: no step and no hole.
- **Files changed:** roads.glb and buildings.glb in hempstead and town-centre, and terrain.glb in town-centre. The
  other nine regions are byte-identical.
- **The ground:** in town-centre, two vertices behind the west ramp are 0.45 m lower (547882/120752-754, at a house's
  front; main had already cut them 1.3 m from the DTM). Nothing else moved.
- **Doors** (the issue's "no front door's ground or floor moves" is amended on #97: doors stand on the drawn ground).
  - Seven doors at the terrace stand 0.14-0.18 m lower. They stood on the frontage fill (ground + 0.15 m) and now
    stand on the ground.
  - The door at 547891/120755 lost its step; hempstead's `front_steps_short` went 2 -> 1.
  - One town-centre house (547896/120762) counts a storey more from its lower front ground: door and two rows of
    windows, as its neighbour has. The roof is unchanged. The storey count's sensitivity is the buildings lane's.
- **Town-centre away from the stretch.** It had no no-room strip, so `plan`'s second `surfaced` pass runs there
  for the first time.
  - Outlines move by up to 1.43 mm.
  - `paved` changes by 0.0008 m^2 in 17 slivers.
  - 20.4 m of kerb faces are new, in 16 hairline cracks between paving at one height on both sides.
  - None of it shows at walking height.
- **Tests and checks:**
  - Mutants: 20 of 20 killed (`test_no_pavement.py`).
  - The review's own mutants of build.py's wiring (its own strips only; none) are caught only by the data test on
    a rebuilt world.
  - The gate: `build changed` 8.5 min (all 11 regions); pytest 1,770 passed.
- **UNVERIFIED in Unreal.** Cameras: `world-builder/cameras/97-framfield-terrace.json`.
  - The Blender pairs are in `previews\97\after\pairs\`.
  - The grass bank runs from the road's edge up to the houses, and the band ramps down at both ends.
## D127.4: The flags are laid along their street: the drawn triangles cut where the nearest kerb changes, u along a chain of ways, v out from the kerb, whole flags at the 25 m grid
2026-12-13. #127 step 3, the textures lane's part, in town's `paved_meshes` (town reviews `streets.py`). The
`paving` piece's top (flags.LAID) takes its UVs from the street it lies along (`pipeline/vuckfield/flags.py`):
- **Guides** (`Streets.guides`, built in `plan` beside `centrelines`, off decks, reaching REACH_M past the edge):
  every carriageway's line (`road`) and every footway's (`foot`), each with half its width.
- **Chains** (`flags.chains`): guides of one (half width, kind) run on into each other where their ends meet (to
  1 mm): at each such point the pair that turns least joins, if under SPLIT_DEG (45 deg), then the next (a
  T-junction's through street, both of a crossroads'); then a chain is split where it turns by more than 45 deg (a
  corner), and a closed one also half way round.
- **Which chain** (`flags.lay`): each top vertex's score against a chain is its distance from the chain less the
  chain's half width (from its kerb), plus how far it lies past a chain's end that is its nearest point (so a side
  street starting on the main street's centreline does not take the far pavement). The drawn triangles are cut on
  every edge whose ends score least against different chains, where the two scores are equal (linear along the
  edge); every face on a cut edge is cut, laid or not (no T-junction). No cut makes a triangle that
  `streets.sliver_free` would drop (an edge under MIN_EDGE_M or thinner than MIN_WIDTH_M, judged in plan, which a
  drawn triangle can only exceed): where one would, its face's edges stay whole and the face takes the chain at its
  centroid. A cut vertex lies on its edge, so the surface does not move and loses no triangle. Each laid face takes
  the chain at its centroid and gets vertices of its own (one part per chain). A corner's cut runs from where the
  two kerbs meet: a mitre.
- **The frame** (`flags.uv`): u is metres along the chain: each segment owns the quad its vertices' mitre normals
  sweep, inverted exactly (so u is continuous round a bend; the end segments run on past the chain's ends; a point
  in two quads takes the nearer). v beside a carriageway is |d| less half its width: 0 at the kerb, so the first
  course is whole there; on a footway v is d, its courses alike either side of its middle.
- **Phase at seams**: u is a whole number of 450 mm flags where a chain crosses a line of the 25 m grid (region edges
  lie on it, D32.2), less crossings within 5 m of another (the grid's corners); between two, the flags are stretched
  to the nearest whole number (at most 4.5 %). Both regions hold a seam's way alike (D22), so they lay its flags alike.
- **Every other top `paved_meshes` draws** (footway asphalt, path gravel) takes planar UVs in world phase: local
  metres plus the origin's remainder of the material's tile (`streets._planar_uv`). Landmark surfaces
  (`surface_mesh`) keep their local metres.
Why: step 2 laid the flags on the BNG grid, so on every street not running north-south or east-west their joints
crossed the kerb at an angle (#127, 127-paving pair 01), and the 2.7 m flags and 3 m gravel were out of phase at
most seams (D127.3, Known).
Measured: on every region's built files. The change's gate build (da8ab01 on 7fb95df, #147 in; 11 regions in
10.0 min) was compared with town's build of main 7fb95df.
- **What changes.** roads.glb in 9 regions (forge-rise's and new-barn-lane's are the same bytes). terrain.glb differs
  by one JPEG of each worktree's texture cache (T_grass_N, 64 pixels by at most 9 levels, #135), not by this change.
  Nothing else changes.
- **The surface is main's.** No top vertex is lost. The 918 new ones lie on main's edges (to 4.7e-5 m in plan,
  5.6e-6 m in height). Heights at common vertices are equal, and every region's outline and plan area are the same.
  Town-centre's paving goes from 13,149 to 14,504 faces; its roads.glb grows 78 kB (+0.3 %).
- **Distortion.** Of the 10,858 m^2 of flags, 80.3 % is under 2 % (the stretch to whole flags) and 92.9 % under 5 %.
  43 m^2 (0.4 %) is over 20 %, and 22 faces (0.28 m^2) fold.
- **Seams.** Common top vertices in phase: path 84 of 84 (main 24), paving 16 of 16 (main 0), footway 517 of 517 (as
  main).
- **The first course at the kerb** is whole on 2,379 of 2,706 m (87.9 %): town-centre 89.2 %, west-park 91.7 %,
  new-town 70.0 %, nursery-lane 84.8 %, budletts 100 %, ringles-cross 86.4 %. Harlands has 0.9 %: its 11 m are laid
  along a footway.
- **Cost on town-centre:** `plan` +0.3 to 1.2 s, `paved_meshes` +0.5 to 1.5 s.
- **Mutants:** 50 of 56, 5 of 5 and 4 of 4 killed. Two survivors are equivalent; one is in a guard no point reaches.
- **Reviews.** The reviewer: PASS-WITH-NOTES, both notes fixed. Town (`streets.py`, the seams): PASS.
- **No `footway=crossing` way** is in any region's download (town's question about flags at a dropped kerb).
Rejected:
- polygon cells, one per guide (a Voronoi of the guides' samples, `cells` in the first plan on #127): GEOS's ordered
  Voronoi gave overlapping cells on axis-aligned collinear samples, and its coverage union failed ("incorrectly
  noded"); cutting the drawn triangles needs no polygon and cannot move the surface;
- the nearest chain by distance alone: a side street starting on the main street's centreline tied with it across the
  far pavement (a garbled seam down the west High Street pavement);
- each way its own chain: every junction cut the flags across the pavement, and two ways of one street met in a joint
  jump;
- v on a footway from its right-hand edge: its courses depended on which way the way was drawn;
- anchors rounded to a micrometre before deduplicating: 1.4e-6 of a flag between two regions at a seam.
Known:
- chains of other widths (or kinds) that run on into each other keep their own u, so where a way's width changes
  (and where a ring is split) the joints jump across the pavement: 14 such joints within 6 m of the paving in
  town-centre (before #147);
- the first course is whole only where the kerb lies at half the chain's width from its line (87.9 % of the kerb).
  Junction fillets and widenings take a part course, and paving laid along a footway is centred on its line;
- the seam phase is whole flags, not whole tiles: at a seam the joints meet, but the photograph's 6 x 6 flags may
  be shifted by whole flags (before #147, 5 of new-town | town-centre's 10 common vertices were 0.9 m apart modulo 2.7 m; the
  flags' tones are flattened);
- laid parts have vertices of their own, so the drawn normals crease where two chains meet. There are 1,002 such
  places in the 5 regions measured: median 0.02 deg, 34 over 5 deg, the most 23.1 deg (town-centre
  547200.5,121152.5);
- the UV bends only at a mesh vertex, so a face across a footway's kink is stretched (43 m^2 over 20 %);
- the frame's fallback (a point in no quad) was never met in 3.6 M random points round 1,000 chains, nor at any of
  13,439 drawn paving vertices: it is a guard;
- steps' risers still take v in metres above the datum (D127.3); a footbridge deck is footway asphalt (#151).
Consequences: roads.glb changes in 9 regions (the paving's UVs and its cut faces; footway and path UVs move by under
a tile); `Streets` gains `guides` (town's dataclass: a new reader of `plan`'s roads). UNVERIFIED in Unreal:
cameras `world-builder/cameras/127-flags.json`.
## D41.2: An outline left as OSM draws it is trimmed on one side where open ground shows it too big and no offset explains it
2026-12-13. #41. Refines D41.1. An outline D44 and D59 leave as OSM draws it (shared walls, a rejected redraw; not one
standing in a larger building, RUNS_ON) has one side moved in over open ground, its other sides and its shared walls
kept exactly (`outlines._trim`, verdict `redrawn`, why `one side trimmed`):
- the side moves in 0.5 m steps, up to 6 m, until what is left passes D44's own test (OPEN ground deeper than 1 m
  under its own evidence, at least 75 % BUILDING), one block of at least half the area; then on while each further
  step cuts off open ground too, to the building class's edge. Open ground that would part it in two: that side is
  refused (two buildings drawn as one);
- what it cuts off is open ground: at most 20 % BUILDING (D59's limit for trimming a member) and at least half OPEN;
- the side moved is no shared wall (along it, no other outline within 0.3 m); a wall shared across it is shortened;
- refused where a neighbour it touches is drawn over the same open ground in line (its part of the band open ground
  too): trimmed alone, the row would step (D49);
- refused where an offset explains the open ground: a shift of up to 10 m puts the outline right as drawn (D49's
  test, read in the outline's own frame) and leaves it clear of the other outlines as drawn, or its neighbours want
  it too (D49's vote among those the point cloud sees where drawn or moved by it; half is enough);
- refused where what is left stands on a neighbour's roof: the building class under it runs on, through no other
  outline, 4 m^2 into an outline it does not touch.
No slit test (D59's): a touching side is refused, and a neighbour 0.3 m off or more is left more than 1.2 m off.
Why: D41.1 left 56 outlines as OSM draws them and kept #41 open for a one-side trim behind an offset test. Measured on
every region's captured check inputs (main fb667af; pipeline unchanged since), at wip/buildings-41:
- of the 56 left: 8 trimmed (budletts 492854646 Leslie Cars; hempstead 464603929; new-town 454072680;
  ringles-cross 460347873 The Old Cottage; town-centre 421838035 Freeman Forman, 424171399 Monks Walk, 462396005
  The Oast House, 548750613), 1 refused in line (441743636 Paws N Claws), 25 offset (17 by a clear shift, 8 by the
  vote; 460995604's vote passed at its 54th shift of 247), 1 a neighbour's roof (488343698 Ashgrove), 19 no trim,
  2 RUNS_ON. Without the offset test 12 of the 25 would be trimmed (reviewer);
- the trimmed lose 23.5-40.6 % (25.4-97.8 m^2); nothing is added. Drawn roofs against the DSM over the trimmed
  outline (built glbs, main's -> these): 6 of the 8 closer (e.g. hempstead 0.495 -> 0.406 m rms, The Old Cottage
  1.534 -> 1.083, The Oast House 1.694 -> 1.297 with its kiln, D41.3); Freeman Forman 1.048 -> 1.127 and Monks Walk
  0.746 -> 0.765 (both closer by mean |dz|). Monks Walk's gable becomes a flat roof: the LIDAR over what is left reads
  flat at 5.5-6.4 m. Fitted (roof_report), The Oast House: 0.463 on OSM's outline, 0.529 trimmed, 0.413 with its kiln;
- build (a951bc1 against main 9223d56's, every glb compared): buildings change only at the 8 trims and the walls
  (never roofs) of 5 neighbours, redrawn where exposed (budletts 492854647; town-centre 421838017, 421838038,
  421838039, 548750611); town-centre paving +31.8 m^2 (Freeman Forman's freed yard) and footway +6.0 m^2 with its kerb
  (Monks Walk), 15 cm over the terrain as elsewhere; terrain moves only in Monks Walk's freed strip (14 triangles,
  -8.3 to +2.7 cm); a tree beside a trim moves 1-3 m in budletts, new-town and town-centre, and in ringles-cross one
  moves and one more (4.65 m) stands 1.1 m off The Old Cottage's old outline; six regions unchanged. At 60a5956:
  doors on moved sides moved 0.5-3.7 m, same face; check_all +1.2 s in town-centre.
Rejected: the least cut passing D44 (leaves its evidence allowance, a strip 2.5 m deep); the run-on read through
every outline (548750613 read as Ashgrove); BUILDING-only strips (460347873's strip 23 % canopy); D49's vote alone
(4 of the 8 voted offsets left unexplained).
Consequences: the eight trimmed outlines are drawn smaller in the build; their pairs are
`world-builder/cameras/41-one-side-trims.json`. UNVERIFIED in Unreal until the next check. The 25 offset outlines
stay #43's. A trim narrows an outline, so its features can fall under the wing search's sliver rule: The Oast House's
kiln did (D41.3). 8 of the review's 31 mutants of the trim change no outline today and survive its tests (#152).

## D41.3: A tower standing up through the roof chosen without it is a wing hypothesis of its own
2026-12-13. #41. Refines D48 and D65. Once a roof's wings are chosen (D48), and where at least 6 of its LIDAR samples
stand 1.5 m (TOWER_RISE_M) above that roof's top (the single roof's where it has no wings), the search is offered
towers inside the footprint (`wings._tower_boxes`): a hip (and a spire on a place of worship, D65) on every box
between the cut lines that a tower may be (at most 8 m, about square, D65's), lying inside the footprint and holding 6
of those samples, whose fitted top also stands 1.5 m above that top. The search is run again with them; a set with a
tower replaces the choice only where it costs less, hides no wing (D62), and its tower, refined (slid along its ridge
as any wing), still stands 1.5 m above that top. Unlike a wing from a wall (D63), a tower may stand short of the
outline with the roof round it showing (a ledge to D50's count).
Why: D41.2 trims The Oast House (town-centre 462396005) to the building, a 17.1 x 7.5 m rectangle with the roundel's
kiln (11 m up, beside an 8 m ridge) in the middle of its width. On OSM's 10.5 m-wide outline the kiln was a hipped
wing; on the trimmed one the roof was one gable (rms 0.463 -> 0.529). Given the kiln's box, the cost takes it: 0.618
of the single roof's error (ACCEPT 0.7; a spire's shape 0.574). No hypothesis landed on it: every box reached the
footprint's sides or stopped a wing (3 m) short of them (`_sliver`), and the kiln stands 1.6-2.0 m from either side.
The search was to blame, as with The Highlands' gables (D48's lesson). With D41.3 the trimmed house's roof is a gable,
the roundel's flat base and its kiln, a hip 4.6 x 4.0 m with its top 10.8 m up (rms 0.413).
Rejected: ACCEPT or PENALTY looser (0.9 still gave a flat box, and moves every roof); towers gated on the single
roof's top and searched with the other finalists (124 of 6,659 buildings offered towers and 14 roofs changed, 13 of
them complex roofs reshuffled: ledges +2 in west-park 429376080 for 0.002 m rms, +3 in budletts 581343872); a tower
must draw no ledge, as a wing from a wall must not (the kiln's set is refused: the gable stops at the roundel, the
samples beside it read the lower roof, and the set over the gable's whole length costs more); a tower not slid along
its ridge (the kiln is lost the same way); the peak 2.0 m above the top (The Oast House passes with 7 samples of 6;
1.5 m gives 16); refusing The Oast House's trim (the strip is open ground, 3 m deep).
Consequences: measured with roof_report's region_buildings on all 11 regions (worktree code, towers on and off), 11
of 6,659 buildings are offered towers (town-centre 8, new-town 1, budletts 2) and one roof changes, The Oast House's
(two ledges: the kiln stands 1.6-2.0 m in from either long wall). Holy Cross keeps D65's tower and spire.
`_tower_boxes` counts the peak samples before any box, so only those 11 roofs are searched again. UNVERIFIED in
Unreal until a check shoots trim-005 (`41-one-side-trims.json`). Revisit if a tower inside a footprint is missed with
fewer than 6 samples 1.5 m over the roof (a slender spire), or a ridge-top lantern or plant room is drawn as one.

## D22.1: Vuckfield becomes a zombie survival game in the real Uckfield; the player drives
2026-12-13. #22. The owner: "It's going to become a zombie survival game and thus driving is needed." The
realistic, walkable town stays the base (D15's first half stands); D15's deferral of human life is replaced by
milestones in `world-builder/roadmap.md`: M6 the lived-in look (a flowing river #156, trees and hedges #158,
grass #159, parked cars #157), M7 drive (#160), then the game itself, designed with the owner (#162). The same
day the owner chose to start all four M6 slices at once (from the exploration in
`world-builder/memory/research/2026-12-13-foliage-water-cars.md`).
Why: every candidate end product needed the faithful town (D15); the owner has now picked the product, and a
survival game in a real town needs a car the player can drive.
Rejected: D15's "living town" (Mass pedestrians, traffic, routines) as the brief described it; zombies need
different life (AI, navigation), designed in #162.
Consequences: traffic (other drivers) is not planned; parked cars are scenery the player can take. The unreal
lane carries most new work (#155, #156's material, #159, #160, #161); a fifth lane is for the coordinator to
propose if it becomes the bottleneck.

## D155.1: Art assets may be free UE-only (Fab Standard) as well as open; never committed or seeded; an open fallback
2026-12-13. #155. The owner chose, of three options, to allow free assets licensed for Unreal use only (the Fab
Standard License; Epic's UE-only content such as Megascans and City Sample Vehicles) beside open-licensed ones.
Data (OSM, LIDAR, statistics) stays open-licensed. Such an asset is claimed by the owner on Fab (agents cannot
log in), added only to the unreal lane's project, under git-ignored folders that check.py proves untracked; it is
listed in `sources.md` ("Non-open art assets"); everything that uses one has an open fallback so CI and the other
worktrees still build (as D76's textures are fetched into a git-ignored cache).
Why: the repo and the CI seed are public (D19); realistic cars with interiors and photoreal trees are not openly
licensed anywhere, and these are free.
Rejected: open only (no realistic cars with interiors exist under open licences); paid assets as well (not chosen;
a budget is the owner's call when a paid asset is the only way, e.g. #160's final car models).
Consequences: CLAUDE.md's licence rule names this decision.

## D160.1: Cars are realistic and unbranded, shaped on the UK's most common cars, with fictional plates
2026-12-13. #160. The owner chose realistic unbranded cars over real brands. The fleet is about eight body shapes
(supermini, small family hatch, compact SUV, city car, executive saloon, estate) plus vans, shaped on DfT
VEH0120's top ten (Fiesta, Golf, Corsa, Focus, Qashqai, Polo, Yaris, Astra, Mini, 3 Series; 21.5 % of UK cars);
right-hand drive; plates fictional (Brighton's GP-GY memory tags with an I or Q among the random letters, which
real plates never use).
Why: real-brand models are sold under editorial licences that forbid use in games without the maker's
permission; unbranded cars can be published.
Rejected: real-brand replicas (licence), CC BY replicas (few, heavy, and CC BY does not license trademarks).

## D155.2: Every folder under unreal/Content but Python/ is git-ignored, whatever a pack names it; check.py proves it
2026-12-13. #155. UE-only packs (D155.1) land where their tool puts them: Fab's editor plugin picks the folder
itself, and it cannot be set (Megascans likely under `Content/Fab/`, Megaplants under `Content/Megaplant_Library/`,
Bridge's older imports under `Content/Megascans/`), and the launcher's "Add to project" copies a pack's own top
folders (City Sample Vehicles likely `Content/Vehicle/`). So both `.gitignore` and `unreal/.gitignore` ignore
`unreal/Content/*` except `Python/` (the importer, the only committed folder; `Content/Vuckfield/` is its output, D6).
`world-builder/check.py` (`check_unreal_content_not_tracked`) fails if a file under unreal/Content outside Python/ is
tracked, or if git does not answer "ignored" for six probe paths (Fab, Megascans, Megaplant_Library, Vehicle, a
name no pack has yet, a file at Content's top), or answers "ignored" for a new importer file. Packs go only into the
unreal lane's project, `c:\source\vuckfield-unreal\unreal\Vuckfield.uproject`.
Why: no list of names can know the next pack's folder; the probes catch a dropped ignore line before a `git add -A`
publishes a pack. The rule reads git's answer, so either file alone ignoring a pack passes (one stays a spare).
Rejected: naming the known pack folders (misses the next pack); a content plugin of our own for packs (neither Fab
nor the launcher writes there).
Consequences: anything else committed under unreal/Content one day needs its own `!` line in both files and in
check.py's `UE_OURS`. Re-creating the unreal worktree (`new_lane.ps1 unreal`) deletes the packs: move them out
first. `world-builder/mutate.py` copies what check.py reads (world-builder/, CLAUDE.md, .claude/agents and skills,
both ignore files), so its rules can be mutated.

## D145.1: The street tops are cut by constrained Delaunay, and each cluster of vertices under 2 mm apart is welded to one, over the whole top
2026-12-13. #145. Refines D127.2 (one top per piece; its review counted the slits) and #143 (`_merged`).
- **Cut.** `streets._top` conforms each piece with `conform(cdt=True)`: each cell piece (the outline cut by the
  terrain's 2 m triangles) is triangulated by GEOS's constrained Delaunay (`shapely.constrained_delaunay_triangles`,
  shapely 2.1 or later). It keeps every vertex, adds none and tiles the piece exactly, where earcut laid a thin ear
  across a vertex nearly in line with its neighbours. Rail and water keep earcut (`conform`'s default).
- **Weld.** `streets._welded` runs over each surface's whole merged top (the tarmac and each landmark road in
  `surface_mesh`; the paved pieces as one in `paved_meshes`). Each cluster of vertices joined by edges under
  `MIN_EDGE_M` (2 mm, 3D) becomes one vertex: the one on the region's edge, which never moves (D22's seams); else
  the one on most of the terrain's cell lines (2 m verticals, horizontals, SW-NE diagonals); else the least x, then
  y. A face left with two of one vertex is dropped before the rim is read. A weld that would turn a face over in
  plan is undone by keeping that face's three vertices where they were, repeated until none turns.
- **Rim.** `paved_meshes` judges a rim edge on `paved`'s outline (it gets a skirt) and on the road's edge (a kerb)
  within `RIM_M` plus how far the weld moved its ends' clusters (flags.lay's cut vertices take the larger of their
  edge's ends).

Why: `sliver_free` drops every triangle with an edge under 2 mm or narrower than 1 mm. Each one dropped from a top
opens a slit to the ground below, and the outline edge beside it loses its skirt.
- Built glbs, all 11 regions, main d7aadbb against the change (rv145's `holes145.py`, holes over 0.1 mm wide): street
  tops 1,805 holes (3.5 km) -> 372 (0.71 km); tarmac 542 -> 107, paving 1,223 -> 253, landmark roads 25 -> 3.
- Outline edges with no skirt: tarmac 4,418 (5.9 km) -> 318 (0.58 km); paving 8,927 (10.7 km) -> 619 (0.68 km).
- On the plans, earcut alone left 3,930 slits (4.7 km); CDT alone 1,595 (1.8 km); CDT and the weld 186 (83 m).

Rejected:
- Relaxing `sliver_free`'s limits: Unreal drops only corners within 1 um, but the limits guard float32 normals over
  hair-thin faces, and the slits are the triangulation's doing, not the limits'.
- Welding each piece alone: a shared vertex moves in one piece and not its neighbour, opening a slit between them.
- Snapping every vertex to a 2 mm grid: moves every outline, and the region's edge with it.
- CDT for rail and water too: #145 is the streets'. A follow-up issue if their slits are seen.
- Judging the rim at `RIM_M` alone: the first build drew no kerb on 77 m of town-centre's outline (a black slot at
  547612/121824 in the Blender preview), because a rim edge from a welded vertex lies up to the cluster's reach off
  the outline.

Consequences:
- Seams: every top vertex on a region's edge is the same as before. One vertex 0.5 mm inside the ringles-cross |
  town-centre seam now joins the seam's.
- Heights: tarmac moves at most 0.29 mm, landmark roads 0.03 mm. The paving moves where its vertex heights are not
  planar within one terrain triangle (the crossfall and bank rules), where a different diagonal reads them otherwise:
  over 1 mm at about 2,090 probe points, at most 0.32 m at nursery-lane 547539/119636 (a footway falling 1.6 m
  within 1 m, older than this change).
- Buildings: doors and floors follow the redrawn paving (steps.DrawnGround), heights only. new-barn-lane
  547343.5/119536.2 15.5 mm, ringles-cross 547454/122200 2.1 mm, harlands 548045-548053/120405-120415 1.6 mm. No
  door or step count changes.
- Lost: back-to-back skirts with no top over slivers of `paved` under 2 mm wide (town-centre 15.7 m of kerb), which
  were walls 15 cm tall on nothing.
- Triangles: +0.12 % (7,943,634 -> 7,953,284).

Left:
- 24 new holes over 0.1 mm (3.9 m), where CDT fans a triangle under 1 mm wide to two outline vertices 2-20 mm apart
  (new-town 547534.15/120152.23, 1.08 m x 0.39 mm). About 205 faces are still dropped after the weld, of that kind.
- A weld cluster's reach is not capped: 3.7 mm at most today; a chain of points under 2 mm apart would join as one.

UNVERIFIED in Unreal until a check shoots `145-street-slits.json`. Revisit if a thin face's slits are seen (weld a
short edge of a face under 1 mm wide up to about 2 x MIN_EDGE_M), or if a weld's reach passes 2 x MIN_EDGE_M.

## D156.1: The river's material is Single Layer Water, generated in Python; opaque default-lit is its fallback
2026-12-13. #156. M_Water uses the Single Layer Water shading model under the project's SM5 on D3D12, with Nanite
off (D13 unchanged). If Single Layer Water ever costs too much, the fallback is an opaque default-lit material with
the same flowing normal. Translucency is not used for water.
Why: the spike (`experiment.ps1 -Name slw-156`, town-centre's level, 4 views x 13 variants) showed four things.
- The material compiles on PCD3D_SM5: `recompile_material` returned no errors, and the pixel shader has 1048
  instructions.
- The Single Layer Water pass is what draws it: with `r.Water.SingleLayer=0` the river vanishes and its bed shows.
- It gives what the river needs: absorption by depth, the bed refracted at shallow edges, Lumen reflections, and
  ripples from a world-space flowing normal on a mesh with no UVs.
- At an extinction of 20/m it hides the 0.15 m bed (water.py's LIFT_M). At 3/m the woods-floor texture shows
  through.
Rejected:
- Translucent (Surface ForwardShading, opacity 0.85; 1980 instructions): a pale sheet with a hard edge and no depth.
  Lumen front-layer reflections changed little.
- The Water plugin (W2): Experimental, and it duplicates the pipeline's levels in splines.
- Opaque as the first choice (288 instructions): close at a distance, but no depth at the banks.
Consequences:
- M_Water sets its shading model after its graph is wired. Set first, every link recompiled it without the water
  output node, and the log filled with "Failed to compile ... PCD3D_SM5" warnings.
- The normal map comes in water.glb's own material with world-phase UVs (answered on #156).
- Flow comes in COLOR_0 (town).
- Frame cost is UNVERIFIED until a check walks the world with M_Water.
- How murky the river looks is the owner's call: 3/m and 20/m were shot.
## D127.5: Road markings, first cut: centre lines (1008) and give-way lines (1003A), drawn by `markings.py` on the tarmac's own triangles in roads.glb
2026-12-13. #127 step 4 (4a): the textures lane's code, called from town's `street_meshes` (town reviewed it, PASS,
#127). Sizes from TSRGD 2016 and the Traffic Signs Manual, chapters 3 and 5 (OGL v3.0, sources.md).
- **Centre lines** (diagram 1008: 2 m mark, 4 m gap, 100 mm): on two-way trunk, primary, secondary and tertiary
  carriageways 5.5 m wide or more, at 40 mph or less (or no maxspeed; a bare number is km/h), not on a roundabout
  (`junction=roundabout|circular`) and not where `lane_markings=no`. Estate roads (residential) have none.
- **Phase** (seams, D22): the dashes run along `flags.chains` of those carriageways' lines (`Streets.ways`, as
  `guides` takes them: off decks, out to REACH_M), u anchored where a chain crosses the region's own outline
  (`flags._anchored`, module 6 m). Each dash is a whole 2 m centred on a whole period; the gaps take the stretch. A
  dash on a seam is drawn half by each region. A chain wholly inside a region is phased from its first vertex.
- **Stops:** a chain ending on another carriageway stops STEM_CLEAR_M (0.5 m) short of its edge, or of its
  give-way line where that road has a centre line; a way within 45 deg of the chain's line at its end, either way
  (its own; the road carrying on as another class) is no such road; the cut reaches 20 m past that road's edge.
- **Give-way lines** (1003A: two lines 200 mm wide, 300 mm apart, 600 mm marks and 300 mm gaps): where the end of
  a trunk-to-living-street road lies on a carriageway with a centre line (not its own chain), meeting it at more
  than 17.5 deg (SHALLOW 0.3). Their near edge on that road's edge (its narrowest way through the node), across the
  approach half (left of the arriving car: UK traffic keeps left), or the whole width with a mark centred where
  the road is one-way into the junction (`yes` along the way, `-1` against it, or `reversible`) or half its width
  is under 2.75 m; none where a one-way road leads away. The marks run to the kerb however obliquely it meets.
- **Drawn:** clipped to the plan's tarmac and landmark roads (so off decks), `streets.conform(cdt=True)` to the
  terrain's triangles (#145), MARK_LIFT_M (5 mm) over the tarmac's lift (`LIFT_CARRIAGEWAY_M`), one `M_marking`
  mesh in roads.glb, UVs planar in world phase (the paint's 1 m tile). Built on main 9f90dca: 362.6 m^2 in 12,996
  triangles over 9 regions (hempstead's B2102 is 60 mph: almost none; forge-rise and new-barn-lane have no centred
  road), every other glb unchanged; CDT draws all but 53 cm^2 of the clipped marks (earcut: 95 cm^2).
- **Left for 4b (#163):** roundabout entries' give-way lines, roads over 40 mph (1008's larger module), marks on
  decks, warning lines (1004) before junctions, zebras, give-way triangles.

UNVERIFIED in Unreal until a check shoots `127-markings.json` (how 5 mm of paint reads, on the red High Street too).
Revisit if a mark is seen floating or sunk, or a seam's dash does not meet.
## D148.1: A shop's trade on its own building way makes it a shop; a shop that can draw no shopfront has a front door
2026-12-13. #148. Amends #0009's shops, and D147.1's note that the frontage fills leave these buildings alone.
1. **`meshes.is_shop` reads an amenity of `osm.SHOP_AMENITIES` on the building way itself**, as `read_shop_points`
   reads it on a node inside the building. It is the constant `streets.plan`'s `trades` reads for the flags (D147.1),
   not a second list.
   - Such a building draws its shopfront on the walls facing a street, and no front door of its own (#0026).
   - `build.py`'s `frontages` follow `is_shop`, so the pavement is run up to these as to any shop (streets' frontage
     fill, gaps under SHOP_GAP_M).
2. **A shop that draws no shopfront is drawn as any building with windows** (its windows from the floor, and its front
   door) **where it has no band at all, or a wall facing a street.** `building_part_groups` draws a shopfront only on
   the walls facing a street (SHOP_REACH_M) of a wing whose eaves stand SHOP_CLEAR_M (0.5 m) over the 3.3 m band, so it
   draws none:
   - on a one-storey shop, near its street or set back (no band: `roofs.shop_band_fits`);
   - on a shop whose only wing tall enough for the band stands back from the street, its low wing in front
     (`_faces_street`, read as `street_wall` reads a wall).

   Such shops drew no shopfront and no door: no way in. `building_meshes` reads what the shop drew, then draws it
   again as a building with windows.
   - A shop with a band and no wall facing a street keeps its blank band, as before (#154).
3. **The manifest's `counts.shopfronts` counts the buildings that draw a shopfront**, not every shop.

Why:
- **The gap.** 40 owned buildings in five regions carry their trade on the building way, with no shop point inside:
  - town-centre 35: Greggs, Domino's, Nationwide, The Grill...;
  - new-town 1: Kams Fish Bar;
  - budletts 2, nursery-lane 1, ringles-cross 1.

  They drew house windows and a front door among the High Street's shopfronts.
- **Who draws one now.** Three of the 40 are landmarks and draw no facade: The Highlands, the Ringles Cross pub, The Pig
  And Butcher. Of the other 37, 34 now draw a shopfront.
- **Who draws none.** The other three keep their windows and door:
  - Maximum Diner and Relish Bar And Grill: one storey;
  - Amira's Kitchen: a low wing on the street, a tall wing behind.
- **The doors given back.** 21 shops had drawn no shopfront and no door:
  - town-centre 13: McDonald's, Millets, Costcutter, Fuller & Scott...;
  - west-park 4: SLM Toyota, SETYRES...;
  - nursery-lane 2: Co-op Food, Thorne;
  - ringles-cross 1: Bluauto;
  - budletts 1.

Rejected:
- **`office=*` too** (16 more in town-centre: estate agents, solicitors). D147.1 left them out of the flags for the same
  reasons, and an office point inside a building makes no shopfront either.
- **A front door for every shop that draws no shopfront** (the first version). It also redrew 11 units on Bell Lane
  (west-park), each tall enough for the band but with no wall near a street: windows from the floor and a house's door
  on a tyre fitter and a self-storage block, where they had a blank band. Their look is #154's question (a shopfront on
  a wall facing a car park or a yard).
- **Deciding before drawing, from the eaves** (the second version: a door where no wing's eaves clear the band). A
  shop whose tall wing stands back from the street passed it and drew neither: Amira's Kitchen lost the door it had
  on main, and Fuller & Scott and Thorne stayed without one (review).
- **Only where a wall faces a street** (the third version: the street clause alone, without the second's eaves test,
  which the review's tested fix had kept). One-storey shops set back further than SHOP_REACH_M (Bluauto, the Scout
  Hut) lost the door the second version gave them.
- **A lower shop band for a one-storey shop.** Its 3.3 m tile would be cut; drawing that is the textures lane's.

Consequences:
- **Changes by region**, against main's build (31b95c1), every region rebuilt:
  - **town-centre:**
    - buildings: shopfronts +1,732 m², front doors 1,838 to 1,819;
    - roads: paving 9,039 to 9,435 m² (+396 m² of frontage fill, most at Greggs and Aroma, Domino's and Nationwide,
      PizzaExpress), kerbs +2.6 m², kerb faces re-cut at about 20 places, net about zero;
    - terrain: re-shaped under the fills, 7 patches of grass.
  - **new-town, nursery-lane, ringles-cross, budletts, west-park:** buildings.glb only.
  - **The other five regions:** their glbs unchanged; harlands' and hempstead's `counts.shopfronts` 1 to 0.
- **Neighbours.** The only building not a shop to change is Cranwell Wealth Solutions (422954705), where a fill now
  reaches its front: its floor and door rise 0.17 m onto the paving, its two rows of windows the same.
- **Fuller & Scott's new door** (468507870) is town-centre's one door on the terrain (`doors_on_terrain` 0 to 1, #94):
  1.44 m tall under eaves 1.49 m over its floor, its sill 0.14-0.16 m under the paving in front. Camera
  `fuller-scott-door`; the owner's eye decides whether a door that low is better than none.
- **`counts.shopfronts`** falls to the shopfronts drawn: town-centre 148 (not the 164 shops), west-park 58 (73),
  nursery-lane 1 (3), ringles-cross 0 (1); every landmark shop draws none.
- UNVERIFIED in Unreal until a check shoots `148-trade-shopfronts.json` (10 cameras).
- Revisit with #154, and if the owner finds a one-storey shop's house windows wrong.

## D156.2: Water carries its flow in COLOR_0: downstream along its waterway's line, at a speed set by the waterway's kind
2026-12-13. #156. Each water vertex's COLOR_0 holds the flow of the waterway that sets its level, the nearest within
`SEARCH_M`, as `water.level` picks it.
- Direction: downstream along that waterway's line, as `Profile` orients it, so the flow runs the way the drawn level
  falls. Taken as the line's chord `CHORD_M` (4 m) either side of the vertex's nearest point.
- Speed: by kind (`SPEED_MPS`): river 0.4 m/s, stream 0.3, ditch and drain 0.15, canal 0.1, others 0.2.
- Ponds and water that no waterway reaches stand still.
- Encoding (`water.flow_colours`, glTF linear uint8, in Unreal's axes):
  - red: 0.5 + 0.5 x east;
  - green: 0.5 + 0.5 x south;
  - blue: speed / `SPEED_SCALE_MPS` (1.0);
  - alpha: 1.
- The manifest's water entry says so: `"flow": {"attribute": "COLOR_0", "speed_scale_mps": 1.0}`.

Why: the issue's plan was a speed from the fitted level's fall. On the 8 regions with water (captured inputs,
`scratchpad\town-s24\m156*.py`), that fall is not a speed:
- The fitted level is a staircase. One River Uck piece (hempstead w552597851, 668 m) has a median fall over 50 m of 0,
  so Manning's speed ran 0.1 m/s for half of it and up to 1.85 m/s at its steps.
- The fit differs between neighbours, because each region fits over its own reach. At harlands|hempstead the speeds
  of the shared seam vertices were 0.22 m/s apart (COLOR_0's blue 28 apart), which a panned normal map would show as
  a line across the stream.
- Region-independent readings are no better. Within the 60 m both neighbours read alike, the readings themselves do
  agree, to 0.000 m away from a piece's end. But the least-squares slope of those readings over 50 m has 32-47 % of
  stations reading the river rising (p10 -0.009, p90 +0.015, against a mean fall of 0.001-0.005). Over 100 m it is
  still 15-46 %.

The direction does agree across every seam: direction dot 1.0, and COLOR_0 identical at all 37 shared seam vertices of
the four seams that water crosses (town-centre|west-park, town-centre|hempstead, harlands|hempstead,
ringles-cross|budletts). A speed by kind agrees too, by construction.
The spike's Single Layer Water panned at 0.3 m/s and read right (#156, unreal).

Rejected:
- Manning's speed from the fitted level's fall over 50 m: it steps between 0.1 and 2 m/s along a reach, and the two
  sides of a seam disagree.
- Fall from a least-squares fit or a local never-rising fit of the readings within the shared 60 m: it is
  region-independent, but the noise is larger than the fall.
- Speeds kept once per waterway in a shared file (lessons, 2026-12-09: keep a decision read along a stretch in one
  place): no region's data covers a whole way, and it adds a tool and a join step for a look the kinds already give.
- A slower speed toward the banks: on a 2 m grid a stream's vertices are nearly all on its bank. Single Layer Water's
  absorption by depth already fades the edges.
- Flow in TEXCOORD_1 (float, signed, and no tint under M_Default): Unreal writes generated lightmap UVs to channel 1.
  COLOR_0 is the agreed slot (#156), and the importer already checks that it arrives (`_colours_lost`).
- Flow along OSM's drawn direction rather than `Profile`'s: right for at least 6 of the 10 pieces `Profile` reverses
  (culverts and end embankments), but then the flow would disagree with the drawn level. Both are fixed together in
  #167.

Consequences:
- Water heights are unchanged: `level` now shares `_nearest` with `flow`, and all 8 regions' water vertices are
  bit-identical as stored.
- Until M_Water reads it, Unreal's M_Default multiplies the water's base colour by COLOR_0, which makes the water a
  little darker (its base is near black; the look is mostly its reflection).
- The Uck runs west through town-centre and west-park (every river vertex), and south then west through hempstead.
- 10 pieces in 5 regions flow (and are levelled) against OSM's direction, at least 6 of them wrongly: three
  culverts in budletts, one in west-park, the ditch before it, and Ridgewood Stream's 14 m under a road (#167).
- 135 faces (95 m^2) have vertices flowing in opposite directions: 78 where a reversed piece meets its neighbours
  (#167 should count them before and after, review's `rv156\opposed.py`), the rest at tributary mouths, where the
  nearest waterway changes within a triangle.
- A pond that a stream runs through stands still beyond SEARCH_M of the stream, as its level already does (the flats
  rule takes only ponds no waterway crosses). So the flow stops on a line across the open water of budletts
  w103880234 (1,829 of 2,494 m^2 still) and ridgewood w1234334677 (506 of 1,379 m^2).
- Unreal must decode COLOR_0 knowing how it is stored. If its static mesh build keeps vertex colours as sRGB FColor,
  the material sees sRGB-encoded values: still water's 0.5 reads about 0.735.

UNVERIFIED in Unreal until M_Water uses it. Revisit the speeds when the owner has seen the river move, or if a
region's data ever resolves the fall (a bathymetric or water-surface survey).
## D149.1: A check's run leaves earlier import folders; check_plan.py prune deletes them on disk after the record
2026-12-13. #149. In a `build_headless.ps1` run (automation's plan sets `vuckfield_ue.STALE_IMPORTS["defer"]`) the
editor no longer deletes regions' earlier import folders. `check_plan.py prune`, run straight after `record`, deletes
them on disk. Each of these must hold: the record is this plan's run (`plan_made` and `started`), it was a full or
changed run that rebuilt the world level, no `UnrealEditor.exe` runs, the region was re-checked, the run did not
place the folder, and no `.umap` under `unreal/Content` names it. The menu's builds and the surround's one folder are
still deleted in the editor.
Why: 18ef948's full spent 12.3 of its 17.8 min of levels + world on 68 in-editor deletes (25-33 s per buildings
folder: the editor had switched to legacy referencer gathering). On disk, one buildings folder takes 0.03 s and every
region's imports (2,317 files, 1.6 GB) 0.6 s. Scanning the 13 levels (19.5 MB) takes 0.07 s.
Rejected: deleting once at the end of the run in the editor (still on the critical path, still the legacy gatherer);
finding why the gatherers disagree (open-ended, and it still pays for each delete); trusting automation.json alone
(the reviewer showed that a menu rebuild between the run and a manual prune would have lost a placed folder: the
level scan closes it).
Consequences: UNVERIFIED in Unreal until the first check whose bytes changed. Read that run's prune line and the next
editor start's log (no `Failed to load '/Game/Vuckfield/Regions/...`). Folders pile up between a failed or quick run
and the next full or changed run that re-checks the region. The empty `<key>/` folder of a removed file stays.

## D128.1: Every check and experiment pins the editor viewport's screen percentage to manual 100 % before any shot
2026-12-13. #128. `automation.run` (and `experiment.run`) sets `r.Editor.Viewport.ScreenPercentageMode.RealTime` and
`.NonRealTime` to 0 (manual) and `r.Editor.Viewport.ScreenPercentage` to 100 before anything is built or shot. It
records each variable's value before and after in automation.json, and the run log prints them. Each variable is
first set to its value + 1 and read back: an unknown name reads 0, so a renamed mode variable would otherwise look
pinned. A variable that does not take both is named in the record's `error`, logged when pinned, and the run goes on.
A full whose pin failed keeps baseline-full as it was.
Why: sessions came up in one of two sharpnesses, every view 1.55x apart on identical bytes. In one session
(`experiments\screenpct-128`, 14:48), hempstead--aerial's Laplacian energy was:

| variant | effective % | energy | state |
|---|---|---|---|
| default | 72.9 | 4.56 | soft |
| realtime mode 1 | 72.9 | 4.56 | soft |
| manual 50 % | 66.7 | 4.07 | softer |
| manual 100 % | 100 | 7.99 | sharp |
| realtime mode 2 | 100 | 7.99 | sharp |
| `r.ScreenPercentage=100` | 72.9 | 4.55 | unchanged |
| default again | 72.9 | 4.55 | soft |

Effective percentages come from the engine source (the reviewer, 2026-12-13):
- Mode 1 at 1920x1080 is 72.9 % (`BaseEngine.ini [Rendering.AutoScreenPercentage]`).
- Manual 50 % is clamped to 66.7 % by `r.Editor.Viewport.MinRenderingResolution` 720.

The soft and sharp references were 4.66 and 7.19. The shots go through the editor viewport. It reads the RealTime
mode variable when the viewport is realtime (default 1, by display: 72.9 %). When it is not realtime, it reads the
NonRealTime one (default 2, by DPI: 100 %). That is what three sessions chased as textures, streaming and eye adaptation.
Rejected:
- Setting the variables in DefaultEngine.ini: it would change the owner's editor too.
- Mode 2 (by DPI): it drew the same as manual 100 % here, but it still depends on the display.
Consequences:
- The first run with the pin differs from its baseline in nearly every view. It is sharper than both earlier
  states (7.99 against 7.19), so that run's diff is the pin, not a change. Expect it, and let that full's shots become
  the baseline. Land the pin in a batch with no other visual change: one would be lost in that diff.
- UNVERIFIED over a whole check until then.
- The "was" values will most likely read [1, 2, 100] every session. Which variable a session's shots read (the
  viewport's realtime flag) is not readable from Python, so very likely the soft sessions shot through a realtime
  viewport.
- Play-in-editor reads the pinned realtime mode too (`r.Editor.Viewport.OverridePIEScreenPercentage` 1,
  `r.ScreenPercentage` 0). So the walks now draw at 100 % of the PIE pane instead of mode 1's share of it: 74-100 % on
  this PC's 1920x1032 work area, so at most 1.8x the pixels and likely about 1.3x. Compare the first pinned full's
  walks (`real_s`, verdicts) with 9223d56's.
- The pin cannot land alone at the 2026-12-13 pause. Four visual changes since the last full (9223d56) had only
  -Quick runs: #41 44e9bc0, #127 step 3 621f7a8, #97 d16f957, #147 f923385. Each has its camera pairs, judged on
  31b95c1. The first pinned full's region diffs mix them with the pin, so that full cannot judge them; their pairs
  stand. A -Full on main before the pin lands would separate them.

## D156.3: M_Water is built by the importer and drawn by re-parenting the water glb's own material instance onto it; its ripples flow along COLOR_0
2026-12-13. #156 step 4. `vuckfield_ue/water.py` builds `/Game/Vuckfield/Materials/M_Water` in Python each run, like M_Foliage.
- **The look:** murky Single Layer Water, the owner's choice: an extinction of (20, 20, 24)/m and an albedo of
  (0.12, 0.11, 0.07).
- **The ripples:** a world-space normal map, flowing along each vertex's COLOR_0 (D156.2). The velocity is
  (rg x 2 - 1) x b x `FlowScaleMps`, plus a (0.03, 0.01) m/s wind drift.
- **The coordinates:** world XY / `TileM` (4 m). That is east and south, the same phase as textures' world-phase
  UVs, so the mesh needs no UVs or tangents.
- **The normal map:** the parameter `NormalTexture`, which defaults to the engine's water_n.
- **How a mesh gets it:** for every manifest file with a `flow`, the importer re-parents the instance Interchange
  imported for each slot onto M_Water, and sets `FlowScaleMps` from the manifest. The verifier fails a flowing file
  that has a slot off M_Water.

Why:
- **Re-parenting is the switch the normal map needs.** Interchange puts a glTF `normalTexture` in its instance's
  `NormalTexture` parameter. Once textures' T_water_N is in water.glb, it replaces the stand-in, with no unreal
  change. The instance also keeps its name, so the material check (`_measure_materials`) still finds M_water and its
  maps.
- **COLOR_0 reaches the material as written** (5.8 source, #156 comment 7680216211). The experiment
  `water-156b` confirmed it: the `vcolor_probe` drew the Uck green (blue channel 0.4, a river), not red (0.665, an
  sRGB read).
- **The look matches the spike's slw_murky**, which the owner chose: the two shots side by side differ only in the
  ripples' direction (`water-156\`, `water-156b\`, bridge-side).

Rejected:
- **A new instance per water mesh, set on the slot:** the material check would lose `M_water` and its maps.
- **UVs from the glb:** they are not on main yet, and world XY / tile is the same phase.
- **A per-file still-water threshold:** a still vertex has a blue of 0, so its flow is 0 whatever its red and green
  are. A 1/255 error in red or green cannot move a pond.

Consequences:
- **UNVERIFIED** until a -Full builds it, because `__init__.py` and `water.py` are Unreal-side. This covers that
  every water slot lands on M_Water in the levels, the frame cost, and how M_Water looks from the walker.
- Water whose import has no COLOR_0 reads white, which is a fast diagonal flow. Every water file has COLOR_0 since
  0aaa571, and only a file with a manifest `flow` is put on M_Water.
- The seams across the Uck in these shots are steps in the water's level, and the spike shows them too. They are
  town's (D156.2's staircase), not M_Water's.
- Strength 0.6 and the 4 m tile are first guesses, for the owner to judge. They are parameters, so an instance can
  change them.

## D158.1: Crown cards carry CC0 photographed leaves laid at true size, in clumps, on prototypes by kind, crown radius and squat or tall
2026-12-14. #158 step 1. A crown card's texture is composed in `textures.py` from photographed leaves and stored as a
PNG, its cut-out in the alpha:
- **Broadleaf cards** (`leaves_s`, `leaves_m`, `leaves_l`) use ambientCG LeafSet024's beech leaves, cut out by its
  opacity map (`photos.cutouts`). `_spray` lays them in clumps of sprays on twigs:
  - limbs run from the card's foot to each clump;
  - each clump is `CLUMP_R` 0.05-0.15 card widths across;
  - clumps overlap in the middle and keep sky between them towards the rim (`CLUMP_CLEAR` -0.6 to 0.2);
  - all of it stays inside the card's circle.
- **Conifer cards** (`needles`) use LeafSet019's cypress sprays, laid along branchlets on a stem that repeats along v
  (`_branch`).

Every leaf is drawn at its own size: 7.5-10.5 cm for a beech leaf, 20-32 cm for a spray. Each card is pulled to its
kind's mean colour where opaque, in linear light: `LEAVES_MEAN` and `NEEDLES_MEAN`, the procedural cards' means on main
before #158. So a crown's colour from afar does not move. Without the sets, the procedural needle strip keeps that
mean too, through `NEEDLE_COLOUR`. `test_foliage.py` names both values itself.

Crowns get eight prototypes (`trees.PROTOTYPES`, chosen by `crown_variant(conifer, radius, height)` in `detect`; town
agreed the line, #158):
- broadleaf: radius bands with edges at 2.6 and 4.2 m, each squat or tall (h/r from 3.2);
- conifer: radius bands with an edge at 3.3 m.

Their typical sizes are geometric means over the 11 regions' 32,379 trees: the radius per band, the h/r per prototype.

Each prototype's cards come out about one texture wide on a tree of its typical size:
- broadleaf cards are 1.4, 2.55 or 3.9 m, square in the world (an iterated squash undoes the instance's stretch);
- conifer cards are 0.9 m wide (`NEEDLE_SEG_M`), more of them round a bigger tree, the texture repeating along each
  card in metres.

The texture's sampling and the envelope:
- A leaf card's texture never wraps, and a needle card's wraps only along v: `ONE_TILE` takes the axes, and `glb.wrap`
  clamps each one named.
- Conifer card corners reach 1.06 crown radii (was 1.25), because the needle strip fills each card to its corners. The
  needles reach 1.054-1.059 radii. Broadleaves keep 1.18.

Without the leaf sets (CI, `VUCKFIELD_PHOTOS=0`), the cards stay procedural. The needle card is then a strip repeating
along v as well. Refines D25 (procedural sprays, 3 + 2 variants by seed).

Why:
- **Leaves must stay one size.** An instance is scaled (crown radius, crown radius, height), and broadleaf crown radii
  run 1.7-7.0 m (5th-95th percentile). On one prototype, a leaf on a card would come out 4 times larger on a big tree
  than on a garden one. Procedural blobs hid that; photographed leaves do not.
- **Squat and tall need their own prototypes.** Broadleaf h/r falls into two groups: geometric means 2.3 under 3.2,
  and 3.75-5.3 from it. A card made for one is stretched about 2:1 on the other. Broadleaf cards more than 1.25 times
  off their shape fall from 21.1 % of trees to 1.5 % (the re-review's count over the 11 regions, rv158b).
- **Clumps, because a card that is one spray reads as a plate.** At 10-40 m a card is 80-300 px on screen and is drawn
  from its 64-256 px mips, which merge leaves of 2-10 px.
  - s13's sprays filled the card's circle: one piece with 0-4 holes in the 64 px mip. In Blender they read as flat
    plates and, from below, as stacked paper cut-outs.
  - The clumps cover 0.32-0.38 of a card and keep 12-37 pieces and 43-52 holes in the 128 px mip. The test asks at
    least 10 and 15.
  - Overlapping in the middle, a crown is as dense inside its outline as main's: 0.82-0.90 of it opaque, against
    main's 0.83-0.94, in s15's CPU renders of single crowns (`crownview.py`, six views at 10-40 m and from below).
  - It draws 0.82-0.99 of main's crown pixels. The rest is the outline: the leaves stop at the LIDAR radius, where
    main's reached the card corners.
- **The library has no tree sprays.** LeafSet024 is nine single leaves on a 40 cm atlas, and LeafSet019 is the only
  needle set. So the sprays have to be composed.

Rejected:
- **The leaf atlas as the card's texture, tiled.** It shows nine leaves in a grid at 40 cm, unlike any tree.
- **One spray filling each card** (s13): plates at 10-40 m (above).
- **More cards per crown instead of denser clumps** (100 against 76): no denser inside the outline (0.82-0.90), for
  31 % more broadleaf triangles.
- **One prototype per kind with the card size fixed in the world.** The instance scale is the importer's, and changing
  it is unreal's change for every tree.
- **A seed-picked layout within a band (D25's 3 broadleaf variants).** Variety now comes from size and shape; each
  tree's own yaw still turns its layout.
- **JPEG for the card.** glTF's base colour keeps the cut-out only in its alpha.
- **Free UE-only foliage.** The pipeline's sets stay CC0 (D155.1).

Consequences:
- **Prototypes per region:** 8 crown prototypes (was 5). Each glb carries its own PNG: about 0.75-0.84 MB for leaves,
  2.0 MB for needles (was 34 KB). So a region holds 8 crown textures, 4 of them distinct: about 8.8 MB a region, 97 MB
  over the 11 (main about 0.27 MB a region). Unreal may dedupe them later.
- **Triangles per prototype:** 152 for each broadleaf (unchanged); 242 and 516 for the conifers (was 140).
- **Over all 32,379 trees, against main:**
  - card area (what is shaded, overdraw) x1.23;
  - opaque leaf area x0.94: broadleaves x0.90, conifers x1.50;
  - instanced crown triangles x1.13 (4.89 M to 5.51 M).
- **The cache:** sets `ambientcg-LeafSet024` and `ambientcg-LeafSet019`, Color and Opacity only; sources.md rows.
  Fetching them makes every worktree's regions stale.
- `ground.Ground.cover_at(e, n)` is for town's tree context field. Step 2 puts context prototypes on that field.
- **Limits:**
  - The small tall band spreads widest (h/r 3.4-9.3): a fifth of its trees are over 1.5 times off their cards' shape.
  - The large band has no upper edge. 331 of its trees (3.0 % of 11,037) draw their leaves over 1.5 times as laid,
    at most 1.88 times (r 10.0 m).
  - Conifers: 10.5 % are stretched over 1.25 times off their cards' shape (main 8.5 %), and 1.8 % over 1.5 times
    (main 1.2 %). The prototypes' typical h/r is 2.8 and 2.3.
  - A needle card ends in a straight cut across its strip.
- UNVERIFIED in Unreal until a check shoots `158-leaf-cards.json` (5 cameras). M_Foliage reads base colour and alpha
  as before; the glbs' CLAMP_TO_EDGE samplers likely do nothing there (M_Foliage's sampler ignores them), which is
  harmless since every card's rim is clear.
- Revisit if the owner finds one layout per band too regular, the needle cards' ends or the PNGs' import cost
  too much, or the small tall band too stretched (#158).
## D168.1: The testing tools are Python in the editor process: an overlay and fast travel in Play, never in a cooked game
2026-12-14. #168. A position overlay and fast travel run in any Play of the uncooked editor process: Play in the
editor, or the editor's Standalone Game. The editor side is `vuckfield_ue/devtools.py`; the numbers are in
`vuckfield_ue/place.py`, pure Python and unit-tested.
- **The overlay** is in the top right. It shows:
  - BNG E/N and the grid reference;
  - latitude and longitude;
  - the ground's and the eye's height in m OD;
  - the grid bearing with its compass point, the true bearing, and the pitch;
  - the Unreal location and rotation;
  - the level and the region;
  - the build's commit and time, from the importer's report, whose `commit` is new here.
- **Keys:** F6 hides or shows the overlay. F7 copies the view: two camera-file entries, whose id is the grid
  reference and the bearing, and a BNG line, also logged as `VUCKFIELD VIEW`. Tab opens the travel list; in it,
  Up/Down move, Right opens a region, Left closes it, Enter goes. The keys are read each frame from the player's key
  states (`is_input_key_down`), so the game's input assets bind nothing.
- **Console:** `py vf.py <command>`, where the command is go <E N | grid ref>, view <x,y,z,pitch,yaw>, back, list,
  copy, overlay [on|off], where or help.
- **The switch:**
  - At the editor's start, `init_unreal.py` installs a look, twice a second, for a Play to give the overlay to. The
    HUD class is made by Python (`@unreal.uclass`) and given to the player with `client_set_hud`, in Play only.
  - The Python plugin's module is `UncookedOnly`, so no cooked or packaged build runs any of it.
  - No asset refers to it: GM_Vuckfield keeps the engine's HUD.
  - It is off with `-unattended` (every check and experiment), with `-VuckfieldNoDevTools`, with
    `VUCKFIELD_DEVTOOLS=0`, and in a build packaged for distribution.
  - A Play it cannot start in is warned about once, not twice a second.
- **Landing:** a jump traces down in 1 m rings, out to 40 m, and stands the walker on the nearest open ground.
  - Open ground is terrain, a road, rail, the surround, or a landmark within 1 m above the ground under it (a bridge
    deck).
  - It is never a roof, a trunk, another landmark or water. Water has no collision, so it is made query-only on the
    visibility channel while it is traced, and put back to none after, even when the trace fails.
- **The checks:** every check's world-level Play runs `devtools.selftest` after its walks, so the shots and walks run
  without the tools.
  - It turns the look on for itself, so it attaches as the owner's Play does.
  - It makes two jumps to two street viewpoints: the console's `go`, then the travel list's keys. At each it reads
    the overlay's numbers against the manifest: BNG within 0.1 m, the region, the ground within 0.5 m.
  - It then checks a camera-file `view` and back twice.
  - It travels to the first landmark whose place is not open ground, and checks the landing is off it, on open
    ground, facing it.
  - It finds a spot where water is the first thing down, `go`es there, and checks the landing is off the water, on
    open ground, with the water's collision back to none.
  - Last, a copy. The copy never goes to the owner's clipboard.
  - Its verdict joins the check's, and build_headless prints it. Its two shots go to `Saved/Vuckfield/devtools`.
  - `experiment.ps1 -Play` runs it live: the real clipboard (its text put back after), and real F6, Tab and F7
    presses posted to the editor's window.

Why:
- **No C++ toolchain on this PC.** A Python-made class exists only where Python runs, which is the uncooked editor
  process, so nothing has to be kept out of the cook by hand.
- **Keys:**
  - F1-F5 are the engine's view modes (BaseInput.ini), `~` is the console, and Shift+F1 frees the mouse.
  - F8 ejects from Play and F9 is `shot showui`. F10 is a system key to Windows (WM_SYSKEYDOWN, the menu bar). F11 is
    the editor's immersive mode and F12 breaks into the debugger.
  - F6, F7 and Tab are bound by neither the game nor the editor's Play. SViewport stops Slate's Tab navigation.
- **`py vf.py`:** neither Python nor Blueprint can mark a function exec (FUNC_Exec), and `ke *` needs the function's
  name typed. `py <file> <args>` is the plugin's own form.
- **Measured** (experiment `devtools-168`, 2026-12-14): 40 checks PASS live, in 14 s.
  - Nursery Lane's highlands-pub view by `go`, and New Town's roundabout view by the list, each read their BNG to
    the 0.1 m and their ground within 0.04 m.
  - The Highlands (its place is on its roof) was landed 9.0 m off, facing it to 0.001 degrees.
  - The Uck in town-centre (TQ 46924 21199) was landed 1.0 m off, and the water's collision was back to none.
  - The real F6, Tab and F7 presses reached the player's input once the Play viewport had focus.
  - The real clipboard held the camera entry.

Rejected:
- **A Blueprint HUD or UMG widget built by script, like BP_Walker:** it is an asset, cooked into the game unless
  excluded by hand.
- **C++ (a cheat manager, `#if !UE_BUILD_SHIPPING`):** no toolchain.
- **Enhanced Input actions for the keys:** assets in the game's mapping context.
- **The overlay in the top left:** on-screen debug messages and the engine's warnings draw there.

Consequences:
- **UNVERIFIED:**
  - the editor's own start: `init_unreal.py`'s install without `-unattended` runs only under the tests' fake (every
    Unreal run so far had `-unattended`), though the look it installs runs in each check's selftest;
  - the editor's Standalone Game (the experiment ran Play in the editor);
  - how the overlay reads to the owner (legibility, which lines matter).
  The owner's next session answers all three.
- Each check's world Play is about 15 s longer.
- The selftest picks its views and landmark from the manifests. If a lane moves nursery-lane's or new-town's first
  street viewpoint, or the drawn ground drifts more than 0.5 m from a viewpoint's `ground_m`, the check fails, and
  its printed line names the step.
- A packaged game, if one is ever wanted (M7 on), needs these tools again in C++. Revisit then.
Superseded in part by D159.3 (water is solid to object queries alone, not without collision).
## D157.1: Parked cars stand where there is room: drives in front gardens, Highway Code kerbs, bays along car parks' aisles
2026-12-13. #157. The first slice (`cars.FIRST_SLICE`): nursery-lane's households on Nursery Lane, and Highlands Car
Park (416461234). `cars.place` writes `cars.json` in the format unreal gave on #157 (rows read by `fields`, trees.json's
frame, `yaw_deg` = (bearing - 90) mod 360) and a top-level manifest `cars` entry (bodies, palette in sRGB, where,
stats), never under `files`.
1. **Households.** A building of `cars.HOUSES` with a drawn front door (`building_meshes`' new `doors` out-parameter)
   is a household, on the street its door faces. Its cars: 0-3 by Census 2021 TS045's shares over Uckfield's four wards
   (13.0, 39.5, 34.2, 13.3 %); each car's body (the eight of D160.1, mostly superminis and hatches) and colour (DVLA
   via RAC) by share. All seeded by way id (blake2b), so a rebuild parks the same car in the same place.
2. **Drives, by room.** A 2.6 x 5.5 m spot square to the street, from the back of the street surfaces in, 0.3 m clear
   of every building, off the door's path (1.2 m wide: straight out to the street ahead, and the shortest way to any
   street surface) and its flight, off street surfaces, trunks and earlier drives; in the house's own plot (nearer its
   walls than another building's), with no carriageway between its door and it, and within 12 m of the door along the
   street. The nearest to the door's path first, then one beside it, then one behind.
3. **Kerbs, by the Highway Code (rule 243).** Cars a household's drive does not hold stand 0.25 m off a kerb of a
   residential, unclassified or living street, with the traffic, a metre apart, wholly on the carriageway drawn and
   off paving; never within 10 m of a junction's mouth as drawn (from where the other carriageway's edges meet the
   kerb on as far as each corner's 4 m kerb radius, `streets.FILLET_M`, reaches along it: 4 / tan(a / 2) in a corner
   of a, within the fillet's 16 m disk; of a way through the node, its branch nearest that corner; opposite it too on
   a street under 7.5 m), of a dead end, within 15 m of a
   crossing or bus stop, across a drive's or path's mouth (1 m either side; a path mapped to the kerb without a node
   counts), or on a bend (the whole 20 m over which the line turns more than 30 degrees, its
   tangents 20 m apart: a curve of radius under 38 m; read every metre, refusing a metre more; and through a corner
   where two ways meet end to end). A street under 7.5 m keeps one side: the one with more room once its drives'
   mouths are out (a tie: its right). Own street first, then any kerb within 50 m of the door. Every household's first
   car takes its place before any household's second (its drive's cars counted).
4. **Car parks.** 2.4 x 4.8 m bays square to each mapped aisle (a service way through the car park), both sides,
   wholly inside it, off buildings, trunks and street surfaces, side by side; filled to its access's occupancy
   (customers 60 %, private 75 %, else 70 %), at most `capacity` bays; no van in a bay.
Why: room is what every region has; the alternatives are not there. The 2009 aerial photo covers 13 % of nursery-lane
(neither Nursery Lane nor the car park) and 0-15 % of seven of the eleven regions; the EA's 2020 nDSM at 1 m shows no
reliable cars. As built (nursery-lane, 0.5 s): 11 households want 17 cars; 12 on 9 drives (17 spots), 3 at the kerb,
2 unplaced (the turning head's: its kerbs are all forbidden, and the free kerb in reach is taken); 22 cars in 36 bays.
Rejected: drives read off the photo (no cover here; kept for calibrating the rule town-wide where it covers); the
kerb side with more front doors (Nursery Lane's west: its drives' mouths leave room for 1 of 5 cars); kerbs only
within 30 m (the turning head's houses are 33-48 m from the nearest open kerb); a bend as the stretch read alone (a car
4 m from a 90-degree corner); a bend read as the angle between the chords 10 m either side of a point (a curve's turn
over 10 m: town's review found 1,100 m of the town's sharper curves left open, Roman Way's 64 degrees among them); a
junction closed a right angle's 4 m past its edges whatever the corner (the review: 44 of the town's 1,345 corners on
kerb streets 2 m or more short, Knights Meadow's and Keld Drive's about 10 m).
Consequences: drive cars stand on the terrain until town draws each drive's hard standing (#157, town's answer):
`cars.place(drives=)` hands over the drives in BNG as Polygons (each household's spots as one slab, with a car on it
or not: the wedge between spots side by side round a curve, gaps under 0.5 m, and the strip between the spots and
the street's surfaces, a spot standing up to 0.15 m behind them, paved over, down to the street with no ground left
between, and all still off the street and what a drive keeps clear of), for town's step after #158 (not wired yet).
They are known only after
`building_meshes` (the doors) and `trees.detect` (the trunks), which read the shaped ground and the drawn streets: a
layer drawn from them comes after those and cannot reshape the ground under them without moving what was placed on
it. That ground is the streets' grading down to the pavement (D58, D66): it falls 12-31 % under nursery-lane's drive
cars (the DTM under them 1-8 %), and a level stand-in buries or floats a drive car's ends by up to 0.67 m: hence
pitch and roll from the ground as drawn (asked of unreal on #157). A mapped driveway
is drawn as a carriageway, so no drive spot lies on one (124 in the town; none on Nursery Lane); its mouth is closed a
metre past its edges, not past its drawn corners' fillets. With the town-wide step (town's review notes): one-way
streets; a street's ways chained through the nodes where two meet (a split can keep opposite sides, the gap between
cars is lost across it, and a corner one short way further on, past a straight way under 20 m, is not read); car parks
seeded by bay position; kerbs and car parks across a seam (a drive car is its house's region's; a kerb or car park
car the region's holding its middle, half-open box), tested drawn once over every seam; `building=yes` and
`residential` houses (1,467 of the 4,952 buildings within 25 m of a kerb street), whose drives' mouths nothing keeps
clear yet; a junction's mouth read off the drawn edge (`plan.roads_near`) rather than modelled. The reviews' sweeps
of the town's 2,048 junction stretches find the model 50 more than 0.3 m short and 13 more than 3 m (51 and 14 before
each corner read its own branch), for three causes: `_fillet`'s closing merges nearby service ways and aisles into the
mouth (Bolton Close, Mallard Drive, Brookside); a side road bends within 8 m of the node (no one reading along it is
right: bent 50 degrees 4 m out, 7.9 m closed past the drawn mouth); and the inside of a curving street, where the kerb
turns towards the side road past the node (17 of the 50 and part of 9: Shelduck Avenue 2.56 m short, Campbell Close
1.5, Farriers Way 1.3; synthetic, a side road 60 degrees off the inside of a 40 / 60 / 100 m curve: 6.4 / 7.9 / 9.0 m
closed past its mouth). A mouth within 10 m of a split carries onto the next way's kerb (Harlands Mews). The model's
16 m disk copies `_fillet`'s (town's to name, #169). None of these is on Nursery Lane (its junctions closed 10.06-10.2
m past the drawn mouth). UNVERIFIED in Unreal until the importer's stand-ins draw it.

## D158.2: Hedges and shrubs are the 2020 survey's low vegetation drawn as volumes in hedges.glb, each cell read from the raster of the region whose box holds it
2026-12-14. #158. Town. `pipeline/vuckfield/hedges.py`; the input `veg_tops_2020.tif` (tools/point_classes.py: per
0.5 m cell the highest return classed as vegetation, 3-5, in cm over the region's DTM; in the CI seed).
- **Where** (on a window 20 m past the box): veg = the highest of each 2 x 2 cells, on a grid of blocks centred on the
  cells' corners (nothing shifts); low vegetation is veg from 0.8 m with no block over 3.5 m within 1.5 m (a crown's
  edge, which trees.py draws), or veg 0.5-3.5 m within 1.5 m of an OSM `barrier=hedge` (a trimmed hedge). Traced;
  closed by 0.35 m, shrunk by the maximum's growth (0.25 m), opened by 0.35 m (strips under ~0.6 m and lone blocks
  go); less what is kept clear (0.5 m round a building, 0.2 m round what trunks keep off: drawn roads + 0.5 m, street
  surfaces, decks, water, rail), opened by 0.15 m (the cut's slivers); pieces under 4 m^2 dropped.
- **Each cell from the raster of the region whose box holds it** (the region's own past the world's edge). Neighbours'
  rasters disagree near their edges (each binned its points over its own DTM, whose gaps fill differently by where
  the raster ends): 0-118 cells within 25 m of a seam, up to 1.07 m (budletts | ringles-cross); nursery-lane's DTM
  reaches only 10 m past its box, so 14-60 % of its margin's cells are wrong. Read by owner, a seam's two regions see
  one value.
- **What is drawn:** each piece cut at the region's box, taking every corner the piece has within 1e-6 m of the box,
  moved onto it (two neighbours' pieces differ by rounding: a corner one cut kept and the other lost left a rim edge
  half shared, half walled, a 0.1 m slit at nursery-lane | ridgewood); then simplified (Douglas-Peucker 0.1 m) between
  the points where its outline meets the box, which stay. The top at the drawn ground + the piece's height (veg in
  it, carried to the nearest of its blocks past it, blurred a cell) on the terrain's triangles (`streets.conform`);
  walls from the top's outline to 0.3 m under the ground (`streets._skirt`), none along the box where the neighbour
  draws the hedge on past it (`hedges.beyond`: each region cuts the same pieces at its neighbours' boxes too, so it
  knows). A piece's own edge on a seam (the blocks, shrunk, put edges on whole half metres), a piece reaching past it
  too little for the neighbour to draw (5.8 cm, nursery-lane | harlands) and the world's edge are walled. A wall goes
  in the tile of the top face it bounds.
- **Material `M_hedge`** (`textures.SPECS["hedge"]`, opaque, 1 m tile): town's stand-in `textures._hedge` (textures'
  leaves laid five times over a dark leaf-shadow green) until textures' photographed set (agreed on #158). UVs: the
  top planar in metres in the world's phase (`streets._planar_uv`), the walls metres along the outline and up from
  their foot.
- **Manifest:** `files.hedges` = `_export`'s keys + `pieces`, `area_m2`, `material: "M_hedge"`; no `collision` key, so
  collision is on (unreal, #158 comment 21:56); one node `Hedges_<k>` per 100 m tile of the BNG grid. No entry where a
  region draws none.

Why:
- The first-return band (#158, session 24's probe) was a third crown halos, roof edges and cars; the survey's own
  vegetation classes drop roof edges and fences, and on the 2009 photo ~15 of 24 sampled pieces in new-town were
  shrubs or boundary hedges, 4 of the 6 on hard ground cleared by street surfaces.
- Volumes from the cells: a hedge is as long, wide and tall as the survey saw it, and shrubs come with no second rule.
- Every step is local (a few metres) but the area test and Douglas-Peucker, which read a whole piece or line: a piece
  the window cuts runs 20 m past the box, far over 4 m^2; the outline is simplified only between its fixed points on
  the box. So two regions draw a hedge across their seam to meet (test_hedges: synthetic and the built neighbours).
- The keep-out is cut from the smoothed pieces (not from the cells first): one rule, exact to the centimetre, and the
  heights near a street read the hedge's own cells.

Rejected:
- **Strips of the first-return band** (thin connected pieces): 1.35 km in nursery-lane, most of it gaps in woods.
- **Cards along OSM hedge lines (instances):** a hedge varies in width and height; OSM maps 0.5 km in nursery-lane, the
  survey sees ~14 km of outline.
- **Simplifying the whole outline, then cutting:** Douglas-Peucker on a ring reads the whole ring and its start; two
  windows give two outlines at the seam.
- **Each region's own raster everywhere:** up to 1.07 m apart near seams (above).
- **The 2 x 2 maximum on the cells' own grid:** it grows every piece half a cell south-east.
- **No wall where the piece carries on past the box:** a piece whose own edge lies on the seam, or which reaches past
  it by less than the neighbour's simplifying keeps, was left open there.

Consequences:
- The world: 1.91 M hedge triangles (24 % over the rest of the world's 7.97 M; walls 64 %: split where the outline
  crosses the 2 m terrain triangles, as the top is), ~87 MB of glb, 821 meshes (one a tile holding a top). town-centre 462k triangles and 21 MB;
  nursery-lane 776 pieces, 1.08 ha, 97k; harlands 207k; ridgewood 96k; new-town 149k; ~5-15 s a region. Tops without
  the terrain's triangles on narrow pieces would roughly halve that: a follow-up if Unreal's frame time asks.
- A new input file in every region's cache: every lane's regions rebuild once.
- Back gardens fill with shrub masses (the Highlands estate from above): what the survey saw; how it looks is the
  owner's. Hedges are not kept off front steps (25 places, 3.85 m^2) nor door aprons (~317 of 12,163 doors have one
  0.3-0.8 m in front), and the closing fills a gap under ~1 m (a gate): #170.
- `unreal/Scripts/cameras.py` and `pick_cameras.py` do not load hedges yet (unreal, #158).
- The 2009 photo dates the check, not the hedges: the 2020 survey is what is drawn.
- **UNVERIFIED** in Unreal; how it looks is the owner's.
## D168.2: Each level carries the commit it was built at; the overlay reads that, and a report only for an older level
2026-12-14. #168. The overlay in the session 24 screenshot (`experiments\devtools-168\overlay-new-town.png`) read
"build unknown 2026-12-13 22:23". The cause: that world level was built at 22:23 by the -Full on 2b2437b. That was
before 6a5f2db added `commit` to the importer's report, so the report the overlay read named no commit.
- **The stamp:** `build_level` and `build_world` spawn an actor `VuckfieldBuild` before they save the level. It is
  in the folder a rebuild clears, and is tagged `vuckfield_build`, `commit=<sha>[+]` and `built=<ISO time>` (the
  report's). `report_<region|world>.json` records the tags read back (`build_stamp`).
- **The overlay** (`devtools.level_build`) reads the stamp in Play with `get_all_actors_with_tag`. It falls back to
  the report only for a level built before the stamp.
- **The selftest** checks that the level holds exactly one stamp and that the build line names a commit from it (7-40
  hex, optionally `+`). A report's commit does not count. So every check proves it in Unreal: every tier builds
  the world level before its walks, and the Play reloads the saved level.
- **`_commit()`** reads HEAD from the repository's own files when git cannot run (not on the editor's PATH, failed,
  or hung):
  - a checkout's `.git` folder, or a worktree's `.git` file (absolute or relative) and its common folder;
  - a loose ref, then `packed-refs`, a symbolic ref followed, or a detached HEAD;
  - only a full commit id counts (an unborn branch or a reftable repository names none).
  It gives no `+` that way, because only git can tell whether files changed.
- UNVERIFIED in Unreal until the next check's selftest. Its 36th check is this one. Until then, an experiment's Play
  on today's `L_uckfield` (built before the stamp) fails that check.

Why:
- A report is a file beside the level, not the level. Each build of that level rewrites it, even a build that fails
  before saving. It is gone when `Saved/` is cleaned, and before #168 it named no commit. The level itself is what the
  Play draws.
- Alternatives:
  - **Matching a report's time to the check that built it** (`verified.json`'s `last_run`) matches by clocks. The
    lane does not do that (lessons, 2026-12-10), and it would only ever help levels built before this change.
  - **A level-wide setting** (WorldSettings) is one more engine type to fake. An actor's tags are plain, cost
    nothing to draw, and are found by tag in Play.
- The owner's editor may be started without git on its PATH (from the launcher). A screenshot from it should still
  name its commit.
- Levels built before this change keep the report's line until the next check rebuilds them. A -Quick rebuilds
  `L_uckfield`; a -Full rebuilds every level.

## D156.4: Water's ripples are our own normal map, T_water_N, 4 m a repeat, in water.glb; its UVs run east and south from the world's origin
2026-12-14. #156 step 3. `textures.py` generates the water's one map, a normal map (`NORMAL_ONLY`, `_ripples`), and
`meshes._material` gives `M_water` it as `normalTexture`, keeping its flat colour and roughness (0.03).
- **The map:** 512 px over `WATER_TILE_M` (4 m, M_Water's `TileM`), glTF's convention (green up the image: north).
  A height field of ripples 0.1 m to 4/3 m long (`WATER_RIPPLE_M`), each a whole number of cycles over the tile, so it
  wraps exactly; amplitude ~ k^-2.5 (`WATER_RIPPLE_POWER`), so the slope's power falls as k^-2 and the longer ripples
  carry more of it; slopes rms 0.1 (`WATER_SLOPE_RMS`) at full strength, differentiated spectrally, seeded. A PNG of
  about 140 KB in each water.glb, named `T_water_N` by `glb.name_images`, REPEAT.
- **The UVs** (`water.uv_m`): metres east and south of world.json's `origin_bng` over the tile, as the glb stores them
  (trimesh's export writes 1 - v, so `uv_m` gives v north); `compact_uv` moves each piece by whole repeats. M_Water
  reads the world level's X and Y, not UVs: these are for every other renderer, in that phase. (A region level puts
  its region's origin at the level's; 6 of the 8 regions with water are 2 m off the 4 m grid there. Nothing shows.)
- **The manifest:** `files.water.flow.normal_tile_m` (4.0), for the importer to set `TileM` from. `untextured: true`
  stays: the water still has no base colour map.

Why:
- **Unreal's M_Water samples whatever normalTexture the glb carries** (D156.3), so the engine's `water_n`, not open
  (D155.1), becomes a fallback only. A map made by our code needs no licence.
- **The spectrum was chosen by looking** (Blender, town-centre's three river cameras and one from the air, s16
  `textures-s16\r\`): k^-2 amplitude (equal slope per octave) read as sandpaper; waves up to 2 m (two cycles a tile)
  showed the 4 m repeat in a lit tiling; ripples to 4/3 m at k^-2.5 read as a slow river's, with no repeat seen from
  35 m.
- **World phase, east and south:** the world level's frame is world.json's origin, and its north (120750) is 2 m off
  the 4 m grid, so BNG's phase or a region's would put the map half a tile from M_Water's. The review found the
  first cut's v running north in the glb (trimesh flips it on export; a test of the UVs before export pinned the
  wrong sign): the tests now read the exported glb.

Rejected:
- **The engine's water_n kept:** UE-only content, and nothing in the glb for other renderers.
- **JPEG:** the map is small as a PNG and keeps its 8-bit normals exact.
- **A photographic CC0 water set:** a photograph of water is a lit surface, not a ripple field; the generated map wraps
  exactly at any tile.

Consequences:
- **UNVERIFIED** in Unreal until a check shoots `156-water-ripples.json` (4 cameras). M_Water's `Strength` (0.6) was
  tuned on water_n; the unreal lane may retune it on this map, and can read `normal_tile_m` into `TileM`.
- The importer's map check (`vuckfield_ue._measure_materials`) wanted `T_x` from any `M_x` with a texture of ours, so
  it counted `M_water` (T_water_N only) as mismatched (review): this lands only after the unreal lane's change that
  asks for `T_x` only where the glb material has a base colour map.
- Every water.glb grows by about 140 KB. Revisit the spectrum if the owner finds the ripples too busy or too calm.

## D157.2: A house's drive is drawn in roads.glb as private ground (M_drive), and drives keep off the hedges the survey saw
2026-12-14. #157. Town. `streets.drive_mesh` and `drive_lift`; `hedges.build`'s third value (the cover);
`cars.place(hedges=)`; `build.py`; `textures.SPECS["drive"]`. (Buildings' cars' stance, D157.2 on their branch, becomes D157.3: this landed first.) Review rv157:
PASS-WITH-NOTES, notes fixed.
- **Drawn:** the households' drives (`cars.place(drives=)`, D157.1: each drive's spots as one slab down to the street's
  surfaces, off them) are one more mesh of roads.glb, material `M_drive`. Private ground: not in the street plan, so
  no door, kerb, pavement piece or flags rule reads it, and it reshapes no ground (it is known only after the doors
  and the trunks, which stand on the shaped ground). On the ground's own triangles (`streets.conform`), cut at the
  region's box; its top `drive_lift` over the ground: on paving's edge the pavement's own lift as drawn (the streets'
  drawn top, `steps.DrawnGround`, read DRIVE_READ_M 2 cm inside the pavement at the point nearest: 0.15 m, lower
  where its kerb caps it, kept within 0.03-0.15 m), so it meets the pavement flush, falling evenly to 0.03 m (the
  tarmac's) 1 m in, and 0.03 m beyond (a drive is not a 15 cm slab across a front garden); a skirt 0.05 m into the
  ground on every edge but the region's own; UVs planar in the world's phase.
- **Its material** `M_drive` (`textures.SPECS["drive"]`, the footway's tile): town's stand-in, the footway's procedural
  asphalt, until the textures lane picks one (block paving, gravel). Not `M_footway`: parked cars are tested off
  paving by its materials (`test_cars`), and textures can give drives their own look without touching streets.
- **Drives keep off hedges,** as they keep off trunks: `hedges.build` hands over each piece as found (whole, over its
  window 20 m past the box), grown by COVER_M (0.101 m: the simplified outline strays at most SIMPLIFY_M from it), and
  `cars.place` adds them to what drives and car park bays keep clear of.
- **The cars stand on the drives:** `build.py` calls `cars.place` once for the drives, draws them, then once more with
  the ground as drawn including them (0.5 s on nursery-lane). The drives do not read the ground (`homes`), so both
  calls find the same ones.
- **The manifest's `counts.drives_m2`** only where a region draws drives: a region with none keeps the manifest it
  had, so an Unreal check does not re-import it (`check_plan.region_print` hashes the manifest).
Why: on nursery-lane, 4 of the 9 drives lay on hedge pieces (13.3, 4.7, 1.3 and 0.9 m^2) and 3 drive cars stood in a
hedge (2.5, 1.06, 0.35 m^2). The hedge is measured (returns the 2020 survey classed as vegetation, 0.8-3.5 m; parked
cars are class 1); the drive is inferred from room (no photo covers Nursery Lane). And both regions at a seam find
the same hedge pieces (D158.2), while a drive is known only to its house's region: a drive that keeps off the pieces
found over the window keeps off the neighbour's hedges too.
Rejected:
- **Hedges keep off the drives** (town's plan of 2026-12-13, on #157): the hedges would be cut by what only one side of
  a seam knows; a piece crossing a seam cut on one side (or split below the 4 m^2 floor) would differ there.
  It would also move `hedges.build` after the doors and the trees. It kept every drive car (12) where this keeps 8.
- **The drive at the pavement's lift all over** (0.15 m): a raised slab with a 15 cm edge across the garden.
- **The drive's edge at LIFT_PAVED_M alone** (the first draft): one mouth on nursery-lane stood up to 8.4 cm over a
  pavement its kerb capped lower, over 1.1 m (review rv157).
- **The drive in `M_footway`:** buildings' built test reads M_footway as paving cars keep off, and one material could
  not be given a drive's look apart from the pavement's.
- **A drives.glb of its own:** the agreed interface was a layer of roads.glb (comment 7680668177); the importer and the
  cars' tests read roads.glb as the street surfaces' file.
Consequences:
- nursery-lane: drives 9 -> 8, their spots 17 -> 11, drive cars 12 -> 8, kerb cars 3 -> 6, cars unplaced 2 -> 3; cars
  in a hedge 3 -> 0. 160.2 m^2 of drives drawn (manifest `counts.drives_m2`). Every other region draws none (only
  the first slice has cars) and its glbs are unchanged.
- Flush: along the drives' outlines beside a pavement, read 1 cm either side every 5 cm, 572 of 572 readings meet its
  top within 1.3 mm (the ramp's own fall over 2 cm); with the edge at LIFT_PAVED_M alone, 21 stood up to 8.4 cm over
  it at one mouth (547615.1/119585.4). Tested as built (`test_drives`).
- The stand-in draws about 10 % lighter than the footway beside it in a photo build (the footway is a photo with wear
  colours, the drive the procedural asphalt with none): the textures lane's to choose.
- No dropped kerb at a drive's mouth: the carriageway's kerb stays (M7 drive, #160).
- A drive crossing a seam is cut at the box with no skirt there, and the neighbour does not draw the rest: none lies
  within 80 m of a seam today; the town-wide step must hand such drives over (buildings' D157.1 list).
- **UNVERIFIED** in Unreal (M_drive is a new material, T_drive its texture); how it looks is the owner's.
## D153.1: Storeys are counted over the door's sill on the ground alone, not over the paving drawn on it, where the door stays put
2026-12-14. #153. A building's floor stays on the ground as drawn at its door (#94: paving and D83's clearance
included), but how many storeys its walls hold is read over the sill its door would have on the ground alone (the
terrain across the door and over a doorstep in front, D74's raised ground included; no street surface): where that
sill is under the floor, `building_meshes` redraws the building with `building_part_groups(count_from=)`, and
`roofs._building_storey` / `_storey_height` count round((eaves + lift) / STOREY_M) rows, fitted under the eaves over
the floor. A floor under that sill (a door kept low, #73) counts over the floor, as before. The recount is kept only
where its door's foot is where it was (to 1e-6 m): a new storey height moves the door's head, and with it which of a
wall's pieces are alike enough for a bay across them (`roofs._door_on_run`), so the door can go to another bay, off
the ground its floor and flight were found on. The manifest counts both (`storeys_recounted`,
`storeys_recount_refused`).
Why: 171 Framfield Road (town-centre 459236795) had two rows of windows on 0.15 m of paving (its front wing's 6.88 m
eaves stood 6.73 m over a sill on it: round(2.49)) and three when #97 took the paving away (round(2.55)): how many rows
a house has must not hang on the paving in front of its door. On a capture of town-centre's building_meshes inputs
(1,968 buildings), lifting the paving 0.15 m changed 24 buildings' rows under the old count and 3 under s21's ungated
recount (459236749, 459236771, 580932596: low wings at the 2.0 m storey clamp, whose eaves really are lower over the
raised floor; not re-measured with the gate, whose 12 refused buildings keep the old count). Over the 11 regions'
captures (`buildings-s24\probe_gate2.py`): 596 buildings' bare sill is under their floor (by 0.04 to 0.20 m where
kept); 584 recounts keep their door's foot bit for bit; 12 would move it 0.001 to 2.66 m (nursery-lane 452763465,
School Cottage: 2.66 m along its wall, the 1.95 m flight under it lost), refused. Against main's build, 27 buildings'
triangles or UVs change (town-centre 15, ringles-cross 5, harlands 2, budletts 2, west-park, ridgewood and forge-rise 1
each; `buildings-s24\diff153.py`, confirmed by the review's own diff), each door's foot, sill and flight where it was.
Rejected: counting over the terrain at the door's point (43 buildings changed against main, 42 gaining a row and 1
losing one, and 4 still flipped with the paving lifted); moving the floor off the paving (the door would stand under
it, #94's buried sills); the recount kept wherever it moves the door (s21's first cut: 12 doors moved, two flights
lost, nursery-lane 452763465's and new-town 457744538's), or the sill loop rerun after it (a door can then bounce
between floors and counts).
Consequences:
- 9 buildings gain a top row of windows: 194-196 High Street 3 to 4; 15 North Row, 3 Mount Pleasant, ringles-cross
  579032406, 15 Lewes Road (ridgewood 462396012, tile-hung) and Maltmead Cottage (town-centre 676049742, weatherboard)
  1 to 2; 89 Framfield Road, 32 New Road and 52 Baxendale Way 2 to 3. 25 of the 27 gain a row on some wing, none
  loses one; 2 change only their storey height.
- 16 of the 27 fall to the storey's floor (2.0 to 2.09 m, from 2.29 to 3.4 m): a low wing whose eaves stand 3.88 to
  4.04 m over the floor gains a second row, so their windows and courses are drawn about 26 % shorter than at
  STOREY_M. Party-wall rows split in 5 pairs (89 Framfield Road, 32 New Road, 52 Baxendale Way, 15 Lewes Road,
  Maltmead Cottage) and join in 2 (15 North Row, 3 Mount Pleasant). A looks call for the owner, on the cameras.
- 15 doors drop with their storey and none rises: 14 to DOOR_STOREY_M's 2.093 m (from 2.13 to 2.85 m: 15 North Row's
  2.85 m door was oversized); 15 Lewes Road's to 1.97 m, under it (doors under 2.093 m: 104 to 105).
- No door's foot, floor, sill or flight moves. Revisit if a refused building's rows read wrong: its door would need
  its bay chosen under the new count and its sill found again. UNVERIFIED in Unreal until the next check shoots
  `153-storeys-over-ground.json`.

## D157.3: A parked car stands on its wheels: cars.json carries the wheel plane's height, pitch and roll
2026-12-14. #157. Each car stands on the plane through the ground as drawn (`steps.DrawnGround`) at its four wheel
points, `cars.WHEELS` (0.8) of its body's length and width about its middle (`cars.stance`). cars.json gains three
columns: `wheels_z_cm`, that plane's height under the car's middle (the four points' mean); `pitch_deg` (nose up +);
and `roll_deg` (left side up +, seen from behind): the turns UE's `FRotator(Pitch, Yaw, Roll)` needs to bring a
body's up axis onto the plane's normal (roll is `atan2(rise to the left, hypot(1, rise ahead))`, as
`FRotationMatrix` rolls about the axis it has pitched); in Python, `unreal.Rotator(roll=roll_deg, pitch=pitch_deg,
yaw=yaw_deg)` by keyword (its positional order is roll, pitch, yaw). `ground_z_cm` keeps its meaning, the ground
under the middle. Unreal agreed both on #157: its stand-in turns about the middle of its base, set at (x_cm, y_cm,
wheels_z_cm).
Why: nursery-lane's drive cars stand on its drives (D157.2), drawn over the streets' grading down to the pavement
(D58, D66): under the cars they fall 14 to 22 % (pitch up to 11.6 degrees, roll up to 5.8), and a level stand-in
buried or floated a drive car's ends by up to 0.65 m at its corners (0.56 m at the wheel points; before the drives
were drawn, 12.6 to 33.1 % and 0.73 m). Kerb cars: pitch up to 6.6 degrees (Nursery Lane's fall); car park cars: up
to 4.3, roll up to 7.0. A body set on the middle's ground and turned floats its wheels where the middle stands on a
hump: on the drives the wheel plane runs from 0.21 m under the middle's ground to 0.03 m over it (kerb cars 0.04 m
under, car park cars 0.07 m under to 0.05 m over); on the plane, each wheel is off the ground by the ground's twist
alone (at most 0.06 m). A Blender look (boxes from cars.json on nursery-lane's glbs, `buildings-s24\car_boxes.py`): the
level boxes' ends hang over the drives' banks or dig into them; turned, each stands on its bank. As built, cars.json
is within 0.001 m, 0.008 and 0.011 degrees of the glbs' ground at the four wheels (the real-data test holds 0.005 m
and 0.05 degrees; the review placed every car through UE 5.8's own FRotator code: up within 0.014 degrees of the
normal).
Rejected: `ground_z_cm` redefined as the wheel plane's height (unreal: a field whose meaning changes in place is one
to grep for, not trust); the middle's ground alone (the wheels float over a hump, and the importer has no height to
correct it with); the bare slope across as roll (off by up to 5 % of it at the drives' pitch).
Consequences: unreal's stand-ins (#157, their half) read `wheels_z_cm`, `pitch_deg` and `roll_deg`. A box stand-in
with its base on the wheel plane digs its corners in by up to 0.135 m on a drive (0.066 m in the car park): about
0.14 m of ground clearance hides it. Every region's manifest `cars` entry changes size (the longer header). No glb
changes; nursery-lane's cars.json does. UNVERIFIED in Unreal until the stand-ins draw it.

## D157.4: Parked cars are drawn by the importer as stand-ins of engine boxes and cylinders, on buildings' wheel plane, checked on the editor's own ground
2026-12-14. #157. Unreal. `vuckfield_ue/parked.py` (new); `vuckfield_ue/__init__.py` (`_place_cars`, `_instanced`,
`_ground_z`); `verify.py` (`CAR_GROUND_CM`); `cameras.py` and `pick_cameras.py` (cars solid); `check_plan.py` (cars.json
in a region's print). Cameras `157-parked-cars.json`. Review rv157: PASS-WITH-NOTES, notes 1, 2 and 4 fixed, 3 tested.
- **Drawn:** each row of a region's cars.json (read by field name) as a painted body from 0.16 m up to the belt line
  (about 0.65 of the height), a dark glass cabin set back and leaning in on it, a painted roof slab and four tyres (a
  van: a glass cab and a painted load box), sized from the manifest's body and per-body shares (`PROFILES`; a body
  the table does not name draws as a family hatch). One actor `<prefix>Cars` per region, one instanced mesh per
  material: a paint per palette colour (`MI_Car_<colour>`, sRGB to linear), glass and tyre, on one master `M_Car`
  (Colour, Roughness) built in Python like M_Foliage. Bodies, cabins and roofs collide (the walker meets a car);
  tyres do not.
- **Where it stands:** at (x_cm, y_cm, wheels_z_cm) turned by FRotator(pitch_deg, yaw_deg, roll_deg), buildings'
  stance (D157.3; all three columns or none, else an error); level on ground_z_cm without them. A part's turn is
  composed with the car's in Python (UE's FRotationMatrix and FMatrix::Rotator), so the tests reach the geometry and
  the editor only adds instances.
- **Checked in the editor:** before any car is placed, a line from 3 m over each car's middle to 3 m under must meet
  the drawn ground within CAR_GROUND_CM (10 cm) of ground_z_cm (a car in a hedge or in the wrong frame is metres
  off), and every row must be drawn with all its parts. The engine shapes must be centred metres, else the import
  stops. The sight tests see cars: cameras.py adds each part's box as a solid; pick_cameras raises its height grid
  over each car's plan box.
- **Built-data tests** (`test_ue_parked.py`): each tyre's foot within 0.15 m of the drawn ground and each floor no
  deeper than 0.10 m into it; every walk's line at least 0.15 m off each car's colliding parts.
  `test_unreal_contract.py` reads cars.json's columns by name.
Why: #157's cars (D157.1-D157.3) needed drawing before the free car pack (#160) is chosen. Boxes from the engine's own
shapes need no asset, no import and no new build output, and read as cars at street distance (a body, a glass band, a
roof, wheels; CPU renders of the five cameras). On nursery-lane: 36 cars, 10 components, 254 instances.
Rejected:
- **A car glb per body from the pipeline:** a new build output and import per region for a stand-in the car pack
  replaces; the importer's instances cost nothing to import.
- **One box per car:** reads as a crate; the glass band and the wheels make it a car at 20 m.
- **The editor tracing its own ground to stand each car:** the pipeline knows the drive (D157.2) and buildings the
  wheel plane (D157.3); the editor checks their ground rather than replacing it, so the previews and Unreal agree.
- **Belt lines at 0.53-0.60 of the height** (the first draft): the glass band read as half the car in the renders.
Consequences:
- On nursery-lane as built (af55dac): ground gaps within 0.1 cm (36 of 36). Tyre feet off the drawn ground by -9.1 to
  +13.9 cm (13 floating and 31 buried by over 2 cm): buildings fit the plane at 0.8 of the length (cars.WHEELS), the
  tyres stand at the axles (about 0.62), and drives' mouths are graded 0.12 m in 1 m. Two floors cut 9.2 and 5.3 cm
  into a drive's crest. To close: one set of wheel points for both (asked of buildings on #157).
- The six kerb cars stand 0.27-0.85 m from eight walks' lines, the -Quick's smoke walk too: the walker's capsule
  (0.34 m) glances off car 8 by 7 cm, parallel; expected to slide by, UNVERIFIED (asked of town and buildings).
- UNVERIFIED in Unreal until a check runs it: the next -Quick or -Full imports and checks nursery-lane's cars, and
  `157-parked-cars.json` shoots them. The car pack (#160) replaces the shapes, not the placement or the check.
## D158.3: Each region's hedges.glb holds one mesh a 500 m tile of the BNG grid
2026-12-14. #158. Town. `hedges.TILE_M` 100 -> 500 m: one mesh (node `Hedges_<k>`) for each 500 m tile of the BNG
grid that holds a top face's middle, each wall in the mesh of the top it bounds, as before. Amends D158.2's 100 m.
Why: Unreal makes each mesh its own asset, built and saved. At 100 m the world had 821 hedge meshes, and they took
~14 of the -Quick's 27 import minutes on f9847c4 (unreal, #158). From that run's town-centre (130 meshes, 462k
triangles, 142 s) and ridgewood (81, 96k, 57 s), about 0.5 s a mesh plus 0.16 s a thousand triangles (two runs, two
unknowns: an estimate): ~7 min of the 14 went per mesh. At 500 m the world has 69 (2 to 9 a region), so that part
falls to well under a minute.
Rejected:
- **One mesh a region** (11 in all): no culling within a region's 1-2 km, for 1.9 M triangles; it saves only ~0.5 min
  more.
- **150 m cells** (the example on #158): ~400 meshes, still ~3.5 min in the per-mesh part.
- **Fewer triangles too** (tops drawn without the terrain's triangles on narrow pieces, about half): the other ~5
  minutes, but it changes what is drawn; a follow-up if import time or frame time asks for it.
Consequences:
- Same triangles, UVs and materials in every region (the set of faces compared against main's build: identical);
  vertex normals change only at corners on the old 100 m lines (23,551), where a vertex's faces lay in two meshes and
  each averaged its own side: 3,847 shading seams on the tops go (two normals at one point, median 8.3 degrees apart,
  up to 107), none come; 866 stay, on the 500 m lines (review rv158).
- Culling is coarser: up to ~136k triangles (town-centre's largest tile) are drawn whenever any of a 500 m tile is in
  view; frame time not measured.
- No camera file: nothing changes to see but those normals. `158-hedges.json`'s four cameras are placed as before
  (cameras.py on the build). **UNVERIFIED** in Unreal: the next check re-imports every region's hedges.glb once.
## D159.1: The terrain carries the grass as TEXCOORD_1, u its density and v its length, from the ground's covers; none on any terrain triangle that touches what is drawn over the ground
2026-12-14. #159, textures' half. Unreal's PCG scatter reads it where its rays hit the ground.

**Where it is stored.** It is `terrain.glb`'s second UV set: `TEXCOORD_1`, a float VEC2, one value per terrain vertex,
interpolated across each triangle.
- trimesh writes a mesh's own vertex attribute as `_grass`. `glb.name_images` renames it (`glb.ATTRIBUTES`).
- The manifest names it: `files.terrain.grass = {"attribute": "TEXCOORD_1", "density": "u", "length": "v"}`.

**Its values** (`ground.Ground.grass`), from the covers the ground's colour reads (`raw_shares`), as (density, length):

| Cover | Value |
|---|---|
| The town's lawn, dense and mown | (1, 0.15) |
| Meadow | (1, 1) |
| Scrub | (0.6, 0.8) |
| A wood's leaf-litter floor | (0.1, 0.5) |
| The countryside, by its fields | from grazed pasture (1, 0.4) to meadow |

- Under a crown the grass is thinner: by `CROWN_THIN` (0.5) times the canopy's share. Litter is not thinned again.
- The colours' blend at the world's outer edge is not applied: the surround grows no grass.

**Bare ground: the triangle rule.** The scatter's ray passes through everything drawn over the ground to the terrain
under it. It reads TEXCOORD_1 interpolated over the terrain triangle it hits (`ImpactUVCoords`), and those triangles
are 2.83 m across, wider than a path.
- So every corner of a terrain triangle that touches what is drawn has none. The ray then reads exactly 0 anywhere on
  what is drawn.
- `Ground.grass` tests each vertex alone: it has none when what is drawn touches `AROUND`, the six triangles round it
  (the grid's cells, split on the SW-NE diagonal as `meshes.TerrainSurface`'s). Both regions at a seam make that test
  alike, and a vertex on the region's edge counts the neighbour's triangles too.
- What is drawn (`build.py`, the bare set): the streets (`roads_near`, `paved_near`), every building near, water and
  bridge decks, the railway's covered ground, the front steps' footprints (`doors`, c1f122e's flights), the drives
  (D157.2) and the parked cars' footprints (#157).
- The terrain is therefore exported after `cars.place`. Its `files` key is reserved where it was, so the manifest
  keeps its order.
- Hedges are not bare. A card inside a hedge is hidden by it, and the hedge's foot keeps its verge. West-park has
  2.97 ha of hedge (2.5 % of it), about 1,300 cards' worth within the scatter's 64 m radius at 4 a square metre;
  90-94 % of hedge ground reads some grass.
- Eaves are not bare either: the grass grows to the wall under them.

**What it costs.** The grass now ends up to 2.83 m short of a path, a kerb or a wall, where the first draft's vertex
rule (none within 1 m) ended it at the kerb but left grass on narrow paths.
- Bare vertices: 32.6 % of west-park's (25.6 % under the vertex rule) and 44.2 % of nursery-lane's.
- The density a ray reads on open ground (nothing drawn over it), against the vertex rule: -9.8 % on west-park,
  -14.5 % on town-centre, -14.7 % on nursery-lane. In the 3 m beside drawn ground: -54 to -56 % (rv159b, `cost.py`).
- terrain.glb grows 2.4 MB a region (22.6 MB over the 11).
- The way back, if unreal's graph drops a point whose unfiltered first hit is not the ground (#159, option b): this
  rule relaxes to the vertex rule, and the verges fill out.

**Known leftovers.**
- `paved_near` keeps the pavement bands not drawn for want of room (#85) and on kept strips (#97). The ground is still
  shaped for them, so they are bare too, with nothing drawn on them: 1,304 m² on west-park. Of the bare vertices
  whose six triangles touch nothing drawn, they make 317 of west-park's 330 and 426 of budletts' 440. The fix is a
  Streets field of the paving as drawn, before the box cut (streets.py's `drawn`, as far as `paved_near`): town's,
  asked on #159.
- A front step or a parked car one region draws over a neighbour's ground, across their seam, is not in the
  neighbour's bare set: the ray reads a little grass there. In the built world: 3 places, about 0.26 m², at most
  u = 0.084 (west-park twice, ringles-cross). The built test holds it under `LEFTOVER_U` (0.1). Unreal's option (b)
  ends it.

**Measured** (11 regions built from this change before its rebase onto #157's drives and wheels; the gate build after
it passes the same tests; the ray's read at 0.25 m over everything drawn, `under.py`):
- On west-park, the ray reads 0 on every street, path, footway, building, front step, landmark and water triangle.
  The first draft read grass on 30.6 % of its paths.
- The built test samples every street (drives too), water and railway triangle, every front step, every wall's foot
  and every parked car, in every region, and reads 0 at each.
- Seams: every seam's vertices agree, but for 2 of new-town|town-centre's 301. A front step 1.6 m from that seam is
  drawn by new-town alone, so the vertices whose triangles reach it are bare on its side only. That is a step in the
  scattered density along 4 m of seam; no ray reads it on anything drawn. The seam test excuses a vertex only when one
  region alone has it bare and that region's own front steps, drives or parked cars touch its six triangles, and
  under 1 % of a seam's vertices.
- Every other glb is byte-identical to main's build; terrain.glb's accessors are too, with TEXCOORD_1 added.

**Why a UV set.** A ray hit can read a UV channel (`ImpactUVCoords`, with `bSupportUVFromHitResults`), but not a
vertex colour (unreal s21).
- Channel 1 was free: s13 found no glb with a second UV set.
- On a new import, Interchange puts generated lightmap UVs in the first open channel, which is 2 here
  (`InterchangeStaticMeshFactory.cpp`, `DstLightmapIndex = FirstOpenUVChannel`).
- The importer imports every changed glb fresh, into a folder named by its content's hash, so the reimport case
  (which keeps the old index, 1) never arises. Unreal's check can assert it (three UV channels, lightmap index 2):
  asked on #159.

**Also in this push:** world.json's `origin_bng` is part of every region's inputs (`inputs.py`'s neighbours part).
The water's ripples run from it (D156.4); town's review of #156 found that moving it made no region stale.

**Rejected.**
- A CPU-readable density texture per region: more files, and a second sampler in the graph.
- PCG's Mesh Sampler on the vertex colour: Beta, and editor-time only.
- The vertex rule alone (none within 1 m): the ray read grass on 30.6 % of west-park's paths (rv159).
- `landuse=recreation_ground` reads as countryside, so playing fields grow long grass. That is #171, with their
  colour and paths: the grass follows the cover the colour reads.

## D158.4: Each tree carries where it grows (riverside, woods, street, garden, field), in trees.json beside the rows
2026-12-14. #158. Town. `trees.with_contexts`, called in build.py straight after `trees.detect`, gives each tree the
first context that holds for its trunk:
- riverside: within 10 m of water (`water.outline`, as trunks keep off it);
- woods: `ground.Ground.cover_at` names wood or scrub;
- street: within 6 m of a carriageway (the street plan's `roads_near`, landmark roads included, and the road
  bridges' decks, which `roads_near` leaves out: a west-park tree 5.4 m from one caught it). Any carriageway:
  service ways and tracks count (by raw OSM about 27 % of the street trunks stand by those alone, 5 % by tracks
  alone); `Streets.public_near` holds the public roads if textures' prototypes come to want those only;
- garden: the town's lawn;
- field: the rest (meadow, the countryside).
trees.json gains `contexts` (the five names) and `context` (one index a row) beside `trees`; the manifest's `trees`
entry gains `contexts` (a count of each). The rows keep their seven fields. `crown_variant` does not read the context
yet: textures' prototypes by context (the split agreed on #158, 2026-12-13) pick from it when they come. Same push:
`Streets.drawn_near` (#159, textures' ask): `paved` as far as `paved_near` reaches.
Why: textures' crown prototypes by context (#158). Built over the 11 regions' 32,379 trees: riverside 8.1 %, woods
60.4 %, street 7.3 %, garden 19.5 %, field 4.8 % (measured first on 10, town-centre's 3,108 not built then: 7.8 /
64.5 / 6.3 / 16.7 / 4.8 %). Scrub goes with the woods: ground.py's scrub is a mapped wood's clearings and edges
(where its canopy is not dense) and mapped scrub; its 5,483 trunks in the 10 regions (4,966 of them woods by the
rule, the rest riverside) stand as a wood's do (canopy share 0.73, height / crown radius 3.24 against a wood's 3.39,
medians), not as a field's (meadow 2.65, countryside 2.84; lawn 2.76). The build's contexts agree with the same rule
read off the drawn glbs (roads.glb's tarmac, the landmark roads, water.glb) for 99.954 % of the 32,379 (review
rv158ctx); 14 of the 15 others lie within 30 m of a seam, where the neighbour draws, the 15th by a road deck (fixed
since).
Rejected:
- **An eighth field in each row:** the importer unpacks `x, y, z, h, r, _, yaw = row` (`vuckfield_ue`), as do
  `tools/preview.py` and `test_trees`. Beside the rows, no reader changes; if unreal comes to read rows by field name,
  the context can move into them.
- **Street within 4 m of a carriageway or a pavement:** the same 6 %, but a footway mapped through a park would make
  its trees street trees.
- **Street before woods:** a wood's edge along a road would take a street tree's shape; 3.6 % of the wood's trees
  stand within 4 m of a road, 5.5 % within 6 m.
- **Scrub as field:** see Why.
Consequences:
- Nothing drawn changes (no prototype reads the context), so no camera file; trees.json and the manifests do. Each
  tree is drawn by one region (#48), so no seam reads it twice. `field` is a fifth context past the four talked of on
  #158 (woods, street, garden, riverside); textures may fold it into another.
- `test_trees`: the rule's order and reaches on synthetic ground (every cover name), the export beside the rows in
  their order, and on every built region a context for each row; trunks within 9.95 m of drawn water are riverside,
  within 5.95 m of a drawn carriageway (landmark roads too) riverside, woods or street; and over 30 m inside the box
  every street trunk within 6.5 m of a drawn carriageway, every riverside one within 10.5 m of drawn water.
## D157.5: A kerb is closed 10 m past a junction's mouth as the carriageway is drawn, read off the drawing, not a model of its fillet
2026-12-14. #157, #169. D157.1's junction rule (rule 243: no car within 10 m of a junction) reads the mouth off the
drawn carriageway (`Streets.roads_near`), which `cars.kerbs` now takes. Along each kerb, every 0.05 m (MOUTH_STEP_M),
0.02 m past its line (MOUTH_READ_M), it finds the stretches past which drawn tarmac runs on (`_departures`; gaps under
MOUTH_GAP_M, 0.5 m, read as drawn on). A stretch is a junction's mouth (`_mouths`) where that tarmac, less the
street's own surface and the continuing way's (below), joins another carriageway's surface within JOIN_M (2 FILLET_M,
the widest gap `streets._fillet`'s closing bridges) of the kerb. A side road's mouth and its rounded corners join it;
so does a way the drawing merged in short of the kerb. The kerb is closed JUNCTION_M past each end, and on a street
under TWO_SIDES_M the far kerb opposite the mouth too, and no further (a driveway's mouth or corners running on there
keep their own MOUTH_M rule). Not mouths: a driveway's, the way continuing the street where only the two meet (its
surface within STREET_DEPTH_M of the node, which is also taken out of the tarmac read past the kerb, so the rounding
of the street's turn into it joins no side road on it), and the drawing's rounding of the street's own kink (it joins
nothing). `_rounded` and `_away`, the model of the fillet (4 / tan(a / 2) along each kerb within its 16 m disk), are
retired.
Why: the model held only for the shapes it was fitted on (lessons, 2026-12-14). Over every residential junction
node in the town's OSM (`buildings-s25\sweep2.py`, the s23 reviewers' sweep, driveways drawn), main's model closed
51 of 2,048 side-road stretches short of 10 m past the drawn mouth by over 0.3 m, 15 by over 3 m, 4 left open, and 3
of 10 split carriageways open. Its misses were side roads bending within 8 m of the node, the inside of a curving
street, at some bearings a corner #169 leaves square, and ways the closing merges in (Belmont Road's service ways
152223055 and 152223047, which end 3.5-5 m short of its kerb). Read off the drawing: 9 short by over 0.3 m, 1 by
over 3 m, none open, no split carriageway open; none is a missed mouth (the sweep calls a stretch a side road's by
distance alone). 3 are slivers where the closing rounds the street's own kink 2.3-3 m before a side road's corner
(Cedars Close twice, Old Timbers Lane); they join no other carriageway, so the closure runs 10 m from the corner, not
from the sliver. 6 are a narrow street's far kerb, drawn on past the stretch opposite a mouth, which is all it closes:
Mallard Drive 30318157 by 8.78 m (driveway 723326815, mapped along the kerb, drawn merged), and slivers of 0.45-0.9 m
on Browns Lane, Uplands Close, Cedars Close, Snatts Road and Markland Way. The prototype that tested only whether the drawn points touched another surface (v2,
`wip/buildings-junctions`) left Belmont's merged mouth open (6 short, 3 open).
Rejected: the model refined further (every new shape found another miss, three reviews running); a mouth wherever
another carriageway's surface lies within JOIN_M of the drawn tarmac, joined or not (a kink's sliver opposite a T
would read as one, the side road's end 1.25 m off across an 8 m street); carrying the far kerb's closure on along its
own drawn edge (town's review, rv157j: 81 % of the metres it added were past driveways); naming the fillet's disk as a
constant for cars to import (#169's request: nothing needs it now).
Consequences: no nursery-lane car moves (all 36 alike on a capture of the build's inputs); the first slice's kerbs
close as before. Over town's sweep (`rv157j\rv_sweep3.py`: every rule, 40 m round each of 546 junction nodes, 1,914
kerb neighbourhoods) it closes 816 m more than the model on 366 and 638 m less on 912; the most it opens is Hereford Way's ring (1211294275, 27-29 m the model closed past the drawn mouth).
The kerbs follow whatever streets.py draws, but JOIN_M must stay the widest gap `_fillet`'s closing bridges: a change
to the closing's radius (#169) changes JOIN_M with it (it reads FILLET_M), a change to its reach or shape must check
it (tests pin a way merged 6 m short, and tarmac 10.25 m off left out). Open, as under the model: a mouth on the
continuing way within 10 m of the node is not carried back onto the street's kerb (Mallard Drive 30318157 at
547910.4,120286.4; Hempstead Lane): the town-wide step's chaining of ways (D157.1) closes it. A way meeting itself
(Keld Close's loop, 60267195) is its own way and closes nothing there, as before.

## D176.1: Virtual shadow maps are written off while the project compiles for SM5
2026-12-15. #176. `unreal/Config/DefaultEngine.ini` sets `r.Shadow.Virtual.Enable=0` (it had `=1` since the
project's start), and the contract test `test_the_renderer_asks_for_nothing_sm5_cannot_do` holds every ini under
`unreal/Config` to SM5: no SM6 shader format added (`D3D12TargetedShaderFormats`, the setting Project Settings
writes in UE 5.8, or its deprecated `TargetedRHIs`), no SM6-only switch on (virtual shadow maps, `r.RayTracing`,
`r.Lumen.HardwareRayTracing`), in any section or device profile.
Why: the project adds no shader format, so it compiles for the engine's `+D3D12TargetedShaderFormats=PCD3D_SM5`
(BaseEngine.ini; every check's log:
`LogRHI: Using Highest Feature Level of D3D12: SM5`), and SM5 is a standing choice (D13: Nanite off, because SM5
draws Nanite meshes' coarse fallback; D36: hardware ray tracing rejected for needing SM6). Virtual shadow maps need
SM6, so they never ran: every shot so far used the fallback shadow maps, and `=1` only made the editor warn "SM6 is
required to use Virtual Shadow Maps" at every open (the owner, 2026-12-14). Saying what is true removes the warning
and changes nothing drawn: in UE 5.8's source every renderer and light gate asks `UseVirtualShadowMaps(platform)`,
which needs Nanite support, and PCD3D_SM5 has none, so requested-but-unsupported and off take one path; the
notification fires only for VSMs or ray tracing requested without SM6 (review rv176).
Rejected: moving to SM6 (#176's option 2: VSMs, Nanite and hardware ray tracing become possible, but it reopens D13
and D36, costs a full shader rebuild on the first open and the first check, and changes every view's shadows; the
owner left the default, option 1); deleting the line (the engine's own default would then decide, and a template or
editor upgrade that turns it on would bring the warning back unnoticed).
Consequences: the -Full that carries it shoots `world-builder/cameras/176-shadows-sm5.json` (shadows into and with
the sun, near and far): before and after should match within noise, and a view that changes is a finding. Revisit
with World Partition and M7's driving (#160), where Nanite or HLODs may be needed: a move to SM6 is its own decision
and changes this test with it (#176's option-2 recipe names `TargetedRHIs`; in 5.8 it is
`+D3D12TargetedShaderFormats=PCD3D_SM6`). Map Check warns about any Nanite-enabled mesh while the value is 0
(`UStaticMeshComponent::CheckForErrors`): every imported mesh has Nanite off (D13), but a Fab asset placed with
Nanite on (D155.1) would be named there.
## D174.1: A drive's top climbs a line of its own from its mouth over ground the streets lowered, never above the survey
2026-12-15. #174. Each drive (each part of the drives' union) is drawn at the higher of drive_lift over the ground
(D157.2: flush with the pavement at its mouth, 3 cm over the ground a metre in) and its own line: from the paving's
edge at the nearest point, as high over the ground there as the pavement's drawn top stands over its own (drive_lift's
reading), rising by the least grade that keeps it 3 cm over the ground at every vertex off the paving's edge, but
never over the survey (the ground before the streets shaped it) + 3 cm (`streets.drive_tops`). Its skirt is an
edging course in `M_kerb` (`DRIVE_EDGE_MATERIAL`), up to ~0.4 m high beside the lowered lawn; `drive_mesh` returns
the top and the skirt as two meshes.
Why: on a hillside the pavements' grading (#40, `_just_enough`) lowers the ground behind a pavement's uphill side a
grid cell deep, 0.35-0.52 m under the survey on Nursery Lane, then climbs a 22-38 % bank to it. A drive on that ground
took a V (7 % down for 1.75 m) and a ridge, and buildings' floor check (D157.6's wheel points, the floor 0.16 m over
their plane) found floors cutting in. Measured on nursery-lane's build inputs (`town-s29\capdrive.py`, `floor174.py`,
`town174.py`): its 8 drive cars' floors were 5 in the drive, the van worst at -0.108 m; now none, the lowest +0.022 m
(a downhill drive this does not change); a van 0.1 m in from each mouth: 7 of 8 in, worst -0.126 m, now 1 at
-0.001 m. Profiles square to the mouths: dips over 2 cm 17 of 24 -> 0 (main's deepest 0.112 m), the grade's largest
change over 1 m 54 % -> 29 % (the downhill drive). The van's pitch -9.6 -> -5.0 degrees. Over a stress set of every
household's drive in 8 regions (`capdrive.py --town`, 938 vans at their mouths), floors in the drive 403 -> 99 and
dips over 2 cm 1,888 -> 504 of 2,720 profiles.
Rejected: a grade change of at most ~10 % over 1 m (#174's first done-when): where the survey sits 0.48 m over the
pavement 3 m in and then turns flat (the city car's drive), no top between the ground and the survey can climb that
and turn that gently; the line turns 15-18 % there and the cars' floors clear. A curvature-limited top over the ground
(needs a 1D solve along an axis a 2D drive has not got; it also stands over the survey). Lowering or raising the lawn
beside a drive (the terrain is shaped before doors, steps, hedges and trees stand on it; raising the vertex row behind
a pavement buries its back edge, the reason `_just_enough` lowered it). The skirt in `M_drive` (a paving block's face
up to 0.4 m high reads wrong: textures on #174).
Consequences: roads.glb's drives in nursery-lane (the first slice) rise on one line over the dip; the bays and kerbs
do not move; the drive cars' stance (cars.json: wheels_z, pitch, roll) follows the new tops through car_ground.
Beside the dip a drive stands up to 0.40 m over the lawn (21 of 211 rim vertices over 0.2 m): it reads as a raised
drive with an edging, the owner to judge (`174-drive-tops.json`); `M_kerb`'s texture is 0.3 m high (`KERB_V_M`), so
7 of 321 skirt tops show up to 0.10 m of its last row stretched. Nursery-lane's downhill and flat-side drives (the
pavement over the ground: its 1 m ramp down, `drive_lift`) are drawn as before. Review rv174 (as buildings,
PASS-WITH-NOTES): the built drive meshes match `drive_mesh` on the captured inputs to 7.5e-6 m; the captured survey
equals a fresh TerrainSurface exactly; 6 of 36 cars.json rows change, all drive cars; unreal's floor test's worst
floor -0.042 -> +0.067 m. For buildings' town-wide step (D157.1) the stress set is not all better than main: 10 of 938
vans' floors lower by over 1 cm (worst ridgewood 547197.6,119498.6, -0.189 -> -0.287 m, a 37 % line over a cutting),
1 newly in (west-park 546860.2,121202.4), 6 profiles with deeper dips (worst hempstead 548274.0,121899.6, 0.040 ->
0.110 m) and 14 with larger grade changes (to 89.5 %); 171 of 877 raised drives take their grade from a vertex whose
nearest paving is not their mouth (a second piece of paving, a footway along a side: hempstead 548099.1,121518.3, a
grade of 0.366 set 6.8 m in, crests and hollows to ~0.15 m, against main's 0.46 m hole). Left as main: 99 of 938 vans'
floors in the drive, on fills behind a downhill pavement and on plots steeper than any drive (40 % rises, 1.4 m drops),
and drives off a carriageway with no pavement; skirts over 0.3 m at 2 % of rim vertices (to 1.09 m on those plots).
Before the town-wide step: a drive spot there wants refusing (buildings' option 3 on #157), and the line its own mouth
(the paving its outline meets, not any near it). The guard "off the paving's edge" (d > MIN_EDGE_M) changes nothing
measured: no vertex near a mouth sets the grade (the pavement stands DRIVE_LIFT_M or more over its ground). A drive
across a region's edge takes its line from its own vertices inside the box (drives are one region's, D157.2).

## D171.1: landuse=recreation_ground is the town, as leisure=recreation_ground is: the playing fields are lawn
2026-12-15. #171, textures (town reviewed the paths). `ground.TOWN_TAGS["landuse"]` gains `recreation_ground`. OSM
tags a playing field either way; the `leisure` form was the town's already, and the `landuse` form fell to the
countryside wherever no other tag, and no building within `BUILT_M` (30 m), reached it.
- So 9 such areas (22.2 ha) drew the countryside's pasture-and-meadow patches, grew its long grass (D159.1) and drew
  an untagged path across them unsealed (#127, `streets.paved_by` by `Ground.in_town`). The town covered West Park
  Recreation Ground's 3 %, Ridgewood's 7 %, Hempstead Fields' 7 %, Harlands Farm's 0 %, Victoria Pleasure Ground's
  27 % and Uckfield Rugby Club's 0 %. Town-centre's three were the town already.
- Now each is the town's lawn: its even mown tint (`textures.COVERS["lawn"]`, with the town's noise and dry
  patches), its grass (1, 0.15), its untagged paths sealed (`M_footway`, with `M_kerb` sides) as a park's are, and
  its trees' context (D158.4) a garden's.
Why: the tag's form should not decide how one kind of place is drawn. Each of the six new grounds holds pitches, a
playground or a hall, or is named a recreation ground (rv171). Measured on the built glbs of all 11 regions, an
archive copy of the change (e0522ff) against main's build (e96432d); terrain vertices 5 m inside each ground:
- Albedo (sRGB, the grass texture's mean times COLOR_0): West Park (89, 111, 55) -> (83, 111, 54); Harlands Farm
  (93, 113, 56) -> (83, 113, 55); Ridgewood (84, 110, 54) -> (80, 110, 53); Hempstead Fields (83, 110, 53) ->
  (80, 110, 53); Victoria (87, 110, 54) -> (82, 110, 54); the Rugby Club's part in hempstead (92, 113, 57) ->
  (88, 113, 56), held nearer the countryside by the world edge's fade. The lawn is (80, 112, 54). The red's spread
  falls with it (West Park's sd 10.4 -> 8.6 of 255).
- Grass length v: West Park 0.60 -> 0.15, Harlands Farm 0.82 -> 0.15, Ridgewood 0.48 -> 0.16, Hempstead Fields 0.33
  -> 0.15, Victoria 0.47 -> 0.15, Rugby Club 0.48 -> 0.14; no vertex's grass grows longer.
- Changed terrain vertices lie within 14.1 m of a ground (rv171). nursery-lane and budletts are byte-identical;
  ridgewood, ringles-cross (1 vertex) and town-centre change terrain.glb only; terrain positions, normals, UVs and
  indices are identical everywhere, only COLOR_0 and TEXCOORD_1 change. Seams agree in all 20 pairs.
- Paths sealed (roads.glb tops, `M_path` -> `M_footway`), 1,249 m² in all: forge-rise 998.6 m² (Victoria Pleasure
  Ground: 468507863, a footway 356 m long, 507 m²; 604706590, 830738434, 604706589 and four stubs), new-town 110.4
  and new-barn-lane 53.9 (604706589's other parts), hempstead 52.0 (704373228's end in Hempstead Fields, extending a
  sealed stretch it had; 9 m² of FP 33 beside a ground), harlands 34.2 (about 17-20 m of FP 12 beside Harlands
  Farm's). Their sides turn `M_path` -> `M_kerb` (`streets.SKIRT_MATERIALS`): 307 m² of skirt, 0.20 m tall at the
  median, up to 0.59 m. Two rural paths gain a short new sealed stretch where they touch the park's paths (604703045
  18.5 m, 801338131 8 m), and two new 2 m unsealed patches open inside newly sealed paths at a ground's edge under
  trees (`paved_by` judges `in_town` in `RURAL_STEP_M` pieces, as on main). Tarmac, paving, markings and drives are
  identical.
- The north end of Boothland Wood lies inside Victoria's outline and is unmapped as a wood. Its floor turns from leaf
  litter to shaded lawn at 201 vertices (forge-rise 139, about 556 m²; ridgewood 21; new-barn-lane 6; density u
  there up by as much as 0.41), and its path 604706590 is sealed for 181 m, 125 m of it under canopy share > 0.5.
  The cause is older: a copse is a wood's floor only outside the town (`ground.py`, #107), as a park's already is;
  #179 gives open ground its woods' floor back.
- Trees' context: 55 trees from field (or a wood's edge) to garden (forge-rise 50, west-park 3, new-town 2), all
  within 0.4 m of a ground; nothing reads the context yet.
Rejected:
- Leaving it to the countryside: mappers tag playing fields either way, and only the `landuse` form fell to it.
- Holding #171 for #179 (town, #171): 181 m of one path is small against 22 ha of playing fields made lawn, and
  #179 takes the path out of `in_town` again with no rule of town's changed. So the known regression until #179 is
  path 604706590, sealed through Boothland Wood's north end, and that floor drawn as lawn.
- One surface for a whole way (town): a long rural path that grazes a park would turn sealed, or the park's own
  stretch unsealed. Town's rule instead, on its own issue: a run shorter than about 10 m (one `RURAL_STEP_M` piece)
  between two runs of the other surface takes theirs; it clears the 2 m patches.
- `landuse=farmyard` (3.8 ha), `leisure=nature_reserve` (3.5 ha, Hempstead Meadow) and `amenity=social_facility`
  (0.4 ha) stay as they are: farmyards and a nature reserve are the countryside's.
Consequences: town reviewed the paths (#171): Victoria's sealed paths are #127's rule (a survey that says otherwise
gives a way a `surface` tag), the kerbs are any sealed park path's, the trees' garden context is right. The test
holds both taggings, `wanted` (the build's filter) and `in_town` 2 m inside and 3 m outside a
field's edge (mut171: 6 of 6 killed). The surround is unaffected (it samples the world's outline, where the edge fade
is the countryside's). Camera file `171-recreation-grounds.json` (8 views; Blender pairs from the air and at eye
level); how it looks is UNVERIFIED until an Unreal check.
## D157.6: A parked car's wheel plane is read at its axles, and a drive car whose floor would stand in the ground parks at the kerb
2026-12-15. #157, with unreal (its 2026-12-14 07:56 proposal) and town (#174). `cars.BODIES` carry each body's half
wheelbase and half track (m): city car 1.15 and 0.725, supermini 1.26 and 0.775, family hatch 1.35 and 0.80, compact
SUV 1.36 and 0.82, executive saloon and estate 1.41 and 0.815, MPV 1.40 and 0.81, van 1.50 and 0.90. These are a car's
axles (0.29-0.33 of its length out) and its tyres' middles ((width - 0.2) / 2), where Unreal's stand-ins draw their
tyres (a test holds them there: across exactly, along within 6 mm of the importer's axle shares). The manifest's
`cars.bodies` publishes both (`half_wheelbase_m`, `half_track_m`). `stance` reads the wheel plane there, in place of
D157.3's 0.8 of the length and width (`WHEELS`, retired). A car on a drive is not parked where its floor would stand
in the ground as drawn (`floor_clear` < 0). The floor is FLOOR_M (0.16 m, the stand-ins' own, `parked.CLEARANCE_M`; a
test holds them equal) over the wheel plane, along its normal, as long and wide as the body. It is read exactly on
the street surfaces drawn, a drive among them: at every corner of the pieces its footprint cuts their faces into
(`DrawnGround.corners`; on a piece the gap is linear, so its least is at a corner). The terrain is read every
FLOOR_STEP_M (0.1 m) or less over the footprint, edges included; no point is more than that / sqrt(2) from a reading,
so a crest of it hides at most that times its turn of slope (on nursery-lane 0.5 mm under the drive cars, 2.3 mm in
the car park; the terrain, a 2 m grid's triangles, could be read at its corners too). A refused car parks at the kerb
as the cars its drive cannot hold (`kerb_order`'s `refused`: in its own round, its body and colour its own). Its drive
is drawn all the same. The manifest counts them (`drive_refused`). Kerb and car park cars are not refused.
Why: the plane was read at the bumpers and the tyres drawn at the axles. In nursery-lane, unreal's review measured
the tyres' feet -9.1 to +13.9 cm off the drawn ground. Read at the axles, the floors of 6 of the 8 drive cars stood
in their drives' tops, the van's 0.106 m: the pavements' grading lowered the ground behind them and the drive climbed
again. Town redrew the drive tops in #174 (D174.1), which landed first; on them no floor cuts in. The rule stays for
the town's other drives (the town-wide step), wherever a crest or a bank stands under a car past its wheels.
Measured on a capture of nursery-lane's `cars.place` inputs with #174's drive tops (the second call, the drives
drawn), against the ground as drawn (DrawnGround: terrain, roads.glb, the landmark roads), as unreal's importer stands
each car (`buildings-s26\place_cars2.py`, `measure_floor.py`; floors also read every 2 cm as a check):

| | Main (with #174) | D157.6 |
|---|---|---|
| Drive cars | 8 | 8, none refused |
| Drive tyres off the ground | -9.1 to +2.4 cm, 11 of 32 over 3 cm | -2.6 to +2.6 cm, none over 3 cm |
| Drive floors over the ground (exact) | not read | +0.021 m at the least |
| Kerb cars, tyres | 6 (3 with no room); -2.5 to +0.6 cm | the same 6; -1.4 to +1.3 cm |
| Car park tyres | -8.8 to +7.6 cm, 5 of 88 over 3 cm | -7.5 to +7.4 cm, 4 of 88: one compact SUV astride a twist in the grass (#177) |
| Floors, kerb and car park | not read | +0.123 m and +0.017 m at the least |

Every car stays where it was; they stand up to 1.8 degrees of pitch, 0.8 of roll and 2.7 cm of wheel height
differently. On the drive tops before #174, the rule refused 6 of the 8 (floors -0.013 to -0.106 m); the 2 it kept
stood +0.021 and +0.037 m clear. On the built glbs, as unreal's test reads them (`buildings-s26\measure_stance.py`),
Nursery Lane's kerb tyres read 1.6-4.3 cm over the ground: `cameras.Scene` takes the landmark glbs as solid, not
ground, so it reads the terrain under Nursery Lane's own carriageway (landmark_nursery-lane, 3 cm over it); on the
ground as drawn they are within 1.4 cm.
Rejected: matching unreal's tyres to the 0.8 (the wheels at the bumpers, the stand-ins' overhangs gone). Refusing a
car whose floor cuts in by more than a margin (unreal's 0.10 m: the floor is drawn, any cut shows). Reading the floor
on a grid over the footprint (the first version: 9 by 5): between its points it kept two floors 1.3 and 3.1 cm into
their drives, before #174 (review). A refused car taking a spare spot on its own drive: the one spare spot that kept a
floor clear (452763447's van, +0.030 m) stood it astride a twist, rolled 6.6 degrees, its tyres 7 cm into the ground
and 7 cm over it. Waiting for #174 to decide (the wheel points had waited a day).
Consequences: unreal's importer can read the wheel points from the manifest in place of its PROFILES' axles, and its
test can hold the tyres tighter. 0.03 m holds on the drives and kerbs on the ground as drawn, but not on Scene's ground
at Nursery Lane's kerb (the landmark road), nor on the car park's twisted bay, which #177's hard standing may level.
UNVERIFIED in Unreal until a check has run on it.
## D177.1: A car park is drawn as hard standing (M_car_park), flush with its aisles, off the banks its outline runs over
2026-12-15. #177. Town, the dress with textures (on #177). `streets.is_car_park`, `car_parks`, `steep`,
`car_park_mesh` (and `_standing`, which `drive_mesh` now shares); `build.densified`; `build.py`; `textures.SPECS`,
`FLAT` and `_make`, `photos.KINDS`, `ground.WORN` for `car_park`.
- **Which:** every closed `amenity=parking` way not tagged `parking=underground`, `multi-storey` or `rooftop` and not a
  building (`is_car_park`). In the town all 64 are `parking=surface` or untagged.
- **Where:** their union, less what is drawn there or keeps it off:
  - the street plan's carriageways (`roads_near`: the mapped aisles stay tarmac);
  - its drawn paving (`drawn_near`: a band left undrawn for want of room, #85, is car park);
  - every building, water and deck, the railway, the drives;
  - the 2020 survey's hedges (`hedges.build`'s cover, as the bays keep off them, D157.2);
  - the terrain triangles the survey (the ground before the streets shaped it) shows steeper than
    `CAR_PARK_SLOPE_MAX` (30 %): there the outline runs up a bank or a wall. They are read on the shared 2 m grid as far
    as `REACH_M` past the edge, so the bare set (#159) past a seam is what the neighbour draws.
- **How:**
  - On the ground's own triangles (`conform`), cut at the region's box. Its top is the ground + 0.03 m
    (`CAR_PARK_LIFT_M`, the tarmac's), so it is flush with its aisles and under a pavement's own kerb (0.120 m median
    where they meet).
  - A skirt runs 0.05 m into the ground on every edge but the region's own, in `M_kerb` (3 cm shows).
  - UVs are planar in the world's phase.
- **What it wears** (textures, on #177): its aisles' tarmac, so neither texture nor wear steps where a bay meets an
  aisle, until the textures lane parts them:
  - `photos.KINDS["car_park"]` is the tarmac's `Kind` (ambientcg-Asphalt015, 2 m); `textures.FLAT`, `SPECS` and
    `_make` give it the tarmac's tile and procedural stand-in;
  - `ground.WORN["M_car_park"]` is the tarmac's wear (a function of place alone).
  - It brings no new set and no new cache file. T_car_park is a second copy of T_tarmac's maps.
- **When:** after the doors, steps, trees and the first `cars.place`. It reshapes no ground, so no door, kerb or step
  moves. It is drawn before `car_ground`, so the cars in its bays stand on it (3 cm up). Its plan joins `bare` (#159).
- **Seams:** the car parks' outlines are densified before the warp, as the roads' are (`build.densified`). So both
  regions at a seam warp them alike, and each draws its side up to the line. Five pairs have one across their seam.
- **Manifest:** `counts.car_parks_m2`, only where a region draws any (hempstead's counts are unchanged); every
  manifest's `textures` gains `car_park`.

Why: OSM maps a car park as an area and its aisles as service ways. Only the aisles were drawn, so the bays were town
lawn: Highlands Car Park's 22 cars stood on grass (unreal's -Full on 5a70592, `157-parked-cars` 01).

Measured on all 11 regions built from it (an archive copy) against main's build:
- Car parks drawn: 5.46 ha of the 7.32 ha inside the boxes (town-centre 2.98, west-park 1.19, budletts 0.48,
  harlands 0.36, new-town 0.13, nursery-lane 0.12, ringles-cross 0.08, forge-rise 0.07, ridgewood 0.04,
  new-barn-lane 0.02).
- Kept off: carriageways 1.45 ha, hedges 0.27, paving 0.08, banks 638 m², buildings 5 m².
- Of the glbs, only roads.glb (M_car_park; M_kerb +129k triangles of edging) and terrain.glb's grass channel (11.8k
  vertices now bare, none gaining grass) change. So do the manifests' `textures` and `build/textures/car_park-*` (T_tarmac's
  maps, byte for byte). Nursery-lane's 22 bay cars rise 3.0 cm (ground_z) and do not move in plan. Rebased on
  D157.6 (3203bdd), their wheels_z, pitch and roll are its wheel plane on the car park's top, within 2.7 cm and 1.8
  degrees of the build before the rebase.

Rejected:
- Drawing car parks in the street plan (as paving): the ground would be shaped for them, moving doors, kerbs, steps and
  trees near 64 car parks, and every rule that reads `paved` would see them.
- The car park on the survey where the streets lowered the ground (as #174's drives): beside an aisle levelled across
  the slope it would stand over the aisle's tarmac.
- Keeping the steep triangles: the station's south side would be tarmac up a 105 % bank, with a 1.87 m pit where the
  levelling of its service road cut into it.
- `M_tarmac` itself: textures could not then dress car parks apart.

Consequences:
- Where the pavements' grading lowered the ground behind an uphill pavement (#40, `_just_enough`), the car park follows
  the grading, as the lawn did: ~1,290 m² lie over 0.1 m below the survey, ~180 m² over 0.2 m. Highlands' north-east
  edge along Eastbourne Road has a trough of 0.3-0.4 m over ~16 m². (#184)
- Where a bank runs through a car park rather than along its outline, the bank rule leaves lawn holes and a tarmac
  crest over them: budletts, about 547461 E, 123131 N (holes of 42, 16 and 4 m²). (#184)
- The survey's low vegetation inside car parks (#181: in west-park's retail park, the parked cars) leaves holes in
  lawn.
- 97 m² of parts are thinner than 0.5 m.
- Bay lines are textures' (markings; an issue once this lands).

## D159.2: The grass's bare set takes the paving as drawn (Streets.drawn_near), not the bands the ground is shaped for
2026-12-15. #159, textures (town's `Streets.drawn_near`, feffef9, D158.4). `build._grass_bare` holds D159.1's bare set:
the carriageways (`roads_near`), the paving as drawn (`drawn_near`, in place of `paved_near`) and the rest as before
(buildings, water and decks, the railway, front steps, drives, parked cars).
Why: `paved_near` keeps the pavement bands not drawn for want of room (#85) and on kept strips (#97), which the ground
is shaped for but nothing covers; D159.1 left them bare as a known leftover and asked town for the paving as drawn.
`drawn_near` is `plan`'s `drawn` after those cuts, not clipped to the box, so it reaches as far as `paved_near` and
both sides of a seam read the same. Measured on all 11 regions built from the change (an archive copy of 9774a26, on
main's eaeb7c1) against main's build (rv159d measured the same):
- 1,007 terrain vertices (4,028 m²) regain grass in six regions: budletts 368, west-park 312, harlands 206,
  hempstead 85, ridgewood 35, town-centre 1. They lie 1.5-4.8 m from the nearest drawn piece, always a carriageway's
  band, and none of their six triangles touches anything any region draws. None loses grass; no other value of
  TEXCOORD_1 changes.
- Only terrain.glb changes, in those six regions; every other glb and json the build writes is main's (inputs.json
  aside: its code hash).
- Seams: 20 seams, 6,070 shared vertices; the only 2 that differ are D159.1's new-town|town-centre front step. 8
  regained vertices lie on the harlands|ridgewood seam, and both sides regain them alike. The built and seam tests of
  the grass pass on all 11 (27 tests).
Rejected: keeping `paved_near` (grass missing on a verge for no reason); cutting the bands out in textures' code
(the paving's drawing is town's: a second copy of its cuts would drift).
Consequences: the scatter's ray still reads 0 on everything drawn (the built test over all 11 regions). Bare vertices
whose six triangles touch nothing drawn: 1,154 on main, 147 now.
- 132 lie on the world's outer edge (105 places; budletts' apron repeats some), where the drawn set ends at the last
  region. They are what is left of D159.1's 317 on west-park (now 5) and 426 on budletts (now 58).
- 15 lie inside the boxes, bare on main too: things in the bare set that nothing draws. Railway ground wider than
  rail.glb draws (hempstead 5, town-centre 1, 2.0-2.3 m from it), a landmark (ringles-cross 1), and an OSM
  `building=service` buildings.glb does not draw (west-park 8, way 1475116448).
No camera: TEXCOORD_1 is read by nothing drawn until unreal's scatter lands (`159-grass-channel.json` covers west-park
then; its grass-school-wood view has 32 regained vertices within 30 m). The vertex rule (D159.1's way back) still waits
for unreal's option (b), D159.3.

## D172.1: A house's drive is red clay pavers in a herringbone, one photographed set pulled to a weathered red
2026-12-15. #172, textures (the drive's shape is town's, #157/#174; reviewed from town's view by rv172). `M_drive`
(`streets.drive_mesh`, in roads.glb) wears ambientCG PavingStones118, pinned in `photos.SETS`: clay pavers in a
90-degree herringbone, photographed with moss in the joints, at the set's own 1.75 m (`textures.DRIVE_TILE_M`,
`FLAT["drive"]`), so each paver lies 175 x 58 mm a pitch. It was the footway's procedural asphalt, town's stand-in.
- `photos.KINDS["drive"]`: its mean pulled to `DRIVE_MEAN` (126, 80, 64) in linear light, one gain over the tile;
  flattened at 0.15 m as the flags are (each paver keeps its own tone; the stains' and the moss's patches go, which
  would repeat every 1.75 m down a drive); 0.6 of its occlusion (the joints), as the flags'; roughness 0.85.
- Without the set (CI, an archive copy) the drive is procedural: the same pavers' colour at DRIVE_MEAN in stretcher
  bond, 30 courses of 10 a tile, 7 mm joints (`_make`). Its courses run east-west on every drive, the fault that
  rejected stretcher bond for the photograph below; a fallback accepts it.
- UVs are unchanged in kind: planar in the world's phase (D157.2), now in 1.75 m tiles. Measured on nursery-lane's
  exported roads.glb: every M_drive vertex's UV times the tile is its BNG east and north to 8e-6 m, whole tiles aside.
Why: an English front drive is most often block paving, and red reads as a drive from the pavement and from the air;
grey asphalt drew it as more pavement. The photograph's own mean (150, 115, 96 in linear light) drew the drives pale
salmon in Blender's sun, lighter than the footway (92, 92, 90) and the red brick behind them (render pairs from the
air, from the lane and low over a drive). At (126, 80, 64) the built map's luminance, taken in linear light, is the
footway's (91.3 against 91.9, as sRGB levels), so a drive is told from the pavement by its colour and its pattern,
not by glare.
Rejected:
- ambientCG PavingStones110 (grey concrete blocks, 217 x 109 mm at its published 3.5 x 1.75 m, herringbone): the right
  block, but grey: from the air the drive reads as more pavement, which is what #172 is to end.
- PavingStones137 (buff blocks, 178 x 89 mm at its published 1.8 m): a good block, a sandy colour few Uckfield drives
  show.
- PavingStones092 (brindle clay, stretcher bond): stretcher bond's courses run east-west on every drive, since the
  UVs are planar in the world; herringbone looks the same whichever way a drive runs.
- A mix by drive (block, tarmac, gravel; the issue's `_pick`): each look is its own material, so a choice per drive is
  streets.py's (town's); one look first, a mix can follow on its own issue.
- Painting the pavers red with `paint` (the target's hue, the photograph's light and shade): the photograph's own
  variation, red to grey-brown pavers, is what makes it read as clay; one gain keeps it.
- An edging of its own (`M_drive_edge`, town's offer on #174): the drive's skirt stays `M_kerb`'s grey concrete, up to
  0.4 m beside the lowered lawn; a concrete edging course round block paving is what such drives have.
Consequences: only Nursery Lane draws drives so far (160 m², nursery-lane's manifest `drives_m2`); every other glb of
every region is unchanged, and every manifest's `textures` gains `drive: ambientcg:PavingStones118` (rv172 compared
all 11). The edging (M_kerb, #174) and the cars on the drives are as they were. The set goes into the shared cache
with the push (`tools/fetch_textures.py`): every lane's builds turn stale by "data" once, as for any new set. At
1.75 m a paver is about 13 % shorter than the common 200 mm UK block (3:1, not 2:1): the owner's look to judge.
Camera file `172-drive-pavers.json` (4 views); how it looks in Unreal is UNVERIFIED until a check. Car parks (#177)
keep the tarmac.
## D159.3: The grass graph keeps a point only where an untagged ray's first WorldStatic hit is the ground; water is solid to object queries alone; the terrain keeps its grass channel past the lightmap UVs
2026-12-15. #159, unreal's half (option b). Three parts, in the prototype graph (`vuckfield_ue/experiment.py`) and the
importer (`vuckfield_ue/__init__.py`, `verify.py`).

**The second ray.** Over each point the Surface Sampler makes on the ground, a second World Ray Hit Query runs
straight down with no tag filter. A Filter Attribute Elements node keeps the point only when both rays name the same
actor (each hit's `ActorReference`).
- Both rays are object queries for WorldStatic (PCG's `CollisionChannel`, `PCGWorldData.h`). So nothing a region file
  draws with collision over the ground grows grass: paths, footways, kerbs, front steps, walls, hedges, landmarks,
  whatever later files draw (each is a StaticMeshActor, WorldStatic).
- Not covered: the instanced meshes (`_instanced`: the cars' bodies and tyres, the trees' trunks), whose components'
  profile is BlockAllDynamic, WorldDynamic. Both rays pass through them, so a card can stand in a car or a trunk.
  Cars mostly stand on paving, which does stop the ray, and D159.1's bare set holds their footprints.
- Both rays start at 500 m (`RAY_TOP_CM`) and run 600 m down, in level cm: not the default (the owner's bounds),
  whose top is the terrain's own highest point, under a roof or crown on the town's highest ground.
- The rays ignore the graph's own cards (`ignore_pcg_hits`). The cards collide with nothing (`NoCollision`,
  `use_default_collision` off), so the walker and every trace pass through grass.
- The filter compares actors, not heights: the two rays run through points a float's width apart, so on a slope
  their heights differ in the last bits.

**Water is solid to object queries alone** (`solid_to_queries`, for every file the manifest gives no collision).
- Its object type is WorldStatic and its collision query-only, so the graph's rays (object queries for WorldStatic)
  stop at its surface and no grass grows in the river.
- It ignores every trace channel, so the walker still wades the river bed, and the camera and visibility traces pass
  through, as with no collision. An object query reads a shape's object type alone, never its responses (Chaos
  `CollisionFilterData.cpp`, `ObjectTypeNarrowFilter`).
- First it lets go of its mesh's collision profile (#185). A StaticMeshActor's component uses its mesh's profile
  (BlockAll) while `use_default_collision` is set, as `AStaticMeshActor` sets it, and takes it back at every register,
  a level's load included (`UStaticMeshComponent::UpdateCollisionFromStaticMesh`). Before this, the importer's "no
  collision" lasted only the build's own session. Measured on `L_west_park`'s one water (`reload-185`); by the
  source, every saved level's river blocked the walker once loaded again.
- The order of the let-go and the setters does not matter (each setter clears the external profile, and a register
  puts it back only while the flag is set); it comes first for the reader.
- The verifier reads it back on every region with water (`queries_alone`, 0 expected); the testing tools' traces
  (D168.1) make it solid to visibility while they trace, and put back what they found.

**The terrain keeps its grass channel.** Interchange builds lightmap UVs into the first open UV channel (channel 2
for the terrain, whose glb carries TEXCOORD_0 and the grass in TEXCOORD_1, D159.1). The verifier asks, for each file
the manifest gives a grass channel k, that every mesh has at least k + 1 channels of its own and its lightmap UVs
built into a channel at or past their count (`uv_sets`: [channels, built into, lightmap index]).
- The lightmap coordinate index is reported, not asserted. The editor read 1 on the terrain, the grass channel
  (pcg-159b2, the terrain as the -Full on 7f5a5d2 left it). The engine reads it only for lightmap shading, and the
  sun and sky light are movable (Lumen): nothing reads it. `r.AllowStaticLighting` is still on, so a lighting build
  would.
- `GetNumUVChannels` counts the source mesh description's channels; the lightmap UVs are made only in the build's
  copy, so they are never counted there.

Why:
- (a) alone (D159.1's triangle rule) leaves the grass up to 2.83 m short of every path and wall, and covers only what
  the pipeline knows is drawn. (b) is exact on anything a region file draws with collision, for one ray a point.
- Water had no collision, so an unfiltered ray passed through it to the river bed and (b) would have kept grass in the
  river. Making it block a custom trace channel would have needed a channel in the project's ini; an object query
  needs nothing new.

Rejected:
- Comparing the two rays' heights: points a float's width apart differ in the last bits on a slope.
- A water collision profile in DefaultEngine.ini: an `unreal/` config change for a state the setters make.
- Asserting the lightmap index equals the channel the lightmap UVs are built into: the editor read 1 on the terrain
  as a -Full imported it (fresh, reimported or reused is not recorded), and nothing reads it under dynamic lighting.
  If static lighting is ever baked, set it then.

Measured (experiment `pcg-159b2`, 2026-12-15 15:55-15:58, `L_west_park` as the -Full on 7f5a5d2 built it, and
`reload-185`):
- (b) drops 16.9 % and 17.1 % of the cards. Of 90,112 cards at the pavilion's three views, 74,909 stand on the ground;
  roads 6,689, buildings 4,157, hedges 3,115, the pavilion 1,242. With (b): 74,909, every one on the ground. At the
  school: 94,208 to 78,109, every one on the ground.
- The ground through the paving, which (b) cannot drop (a card on the terrain with something drawn within 30 cm under
  its foot): 11 of 78,109 at the school, all over roads; 0 at the pavilion.
- The graph raised no warnings. Counting the cards' feet took 3.6-4.2 s a view.
- #185 (`reload-185`, 16:13, 33 s): `L_west_park`'s water read BlockAll as loaded (`use_default_collision` set,
  profile BlockAll), the importer's no collision lost. Set by `solid_to_queries`, then saved, the quiet level loaded
  and the level again: it read solid to object queries alone in the editor and in Play. A building set the old way
  (no collision alone) read BlockAll again after the same load, in the editor and in Play.

Consequences:
- Textures can relax D159.1's triangle rule back to the vertex rule, except beside water, once this is on main and a
  check has passed it.
- The graph is still the experiment's prototype: no level carries it, and its density does not yet read TEXCOORD_1.
  The next slice puts it in the levels.
- Every check's verifier now fails a region whose water collides with the walker or whose terrain lost its grass
  channel. It reads the water back in the build's own session (`use_default_collision` off); no check yet reads a
  saved level back after a load (#185's ask: `experiment.ps1 -Reload` does). UNVERIFIED in a check until the next
  -Full.
- Cars and trunks catch grass until `_instanced` gives colliding instanced meshes the WorldStatic object type (the
  walker is blocked by either), or the graph's rays ask for WorldDynamic too: the slice that puts the graph in the
  levels decides.
- Supersedes in part D168.1 (water's collision: no longer none, but solid to object queries alone).
