# Lane: buildings

Last updated: 2026-12-08
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades and doors (placement; textures are the textures lane's, D70) and the
building parts of meshes (shared with care: build.py,
meshes.py). Queue: `gh issue list --label lane:buildings`.

## Now
- Session 8 handed off after pushing #72 (D72) and #74 (D73) to main (e4591a6..ecc84ce), UNVERIFIED in Unreal. The
  unreal lane shot befores (`experiments\before-72-73-74-76-bfc138a\`); its next check also waits for town's #73.

## Done this session (eighth buildings session, 2026-12-08)
- **#69's review fixes re-reviewed: PASS-WITH-UNVERIFIED.** Five weaknesses, none changing output (the world test would
  catch each), are commented on #69. **#71 and #69 closed** on the Unreal PASS of f13abb8 (`pairs\roofs-71-69-f13abb8\`).
  Pair 01's new footway at Oaklea Way is occlusion: the before's gable ends hid it (02 shows it in both).
- **#72, D72 (7196152): an eave fitted under the 2 m floor is raised to it and the rise refitted there**
  (`roofs._trimmed_rise`), so the ridge is not lifted with it. 20 roofs move, all better (mean -0.122 m rms). Oaklea
  Way 9-17's ridges come down from 6.12-6.33 to 5.70-5.79 m, 0.04-0.14 m over the LIDAR's highest sample. Review
  PASS-WITH-UNVERIFIED.
- **#74, D73 (77e3a0e; fixes 5977fc0, ecc84ce): run-on gables.** A strip ending where the outline turns (30 degrees or
  more), less than a wing short of its side, is offered as a gable whose slope runs on to that side. It is an extra
  option, chosen only if it costs less, fits with at most 0.9 of the old error, hides nothing and draws no ledge.
  - 9 roofs move, all better (mean -0.067 m): the garages 0.396 -> 0.301 (the N-S arm gabled, its west slope run on);
    7 Harlands Mews 0.269 -> 0.226 (a cross gable, the flat top gone); ledged roofs 105 -> 104.
  - The first version's review FAILed it: run-ons offered at party-wall points, and an `_improve` path. Both fixed;
    re-review PASS-WITH-UNVERIFIED.
  - Left: the garages' east arm (#77), 7 Harlands Mews' 2.05 m face, Hempstead Road 470803646's phantom cross gable.
- **Opened:**
  - #77: a dropped flat base frees a wing. The accounting fix moves 113 roofs, 43 of them worse.
  - #79: ordinary wings draw ledges. The new-barn-lane join's 0.03-0.12 m outline shifts flipped 3 and 35 Shepherds
    Way and nursery-lane 430027303 to ledged sets.
- **#78 (the zig-zag on 3 Shepherds Way's wall) is not ours.** Blender at the same camera shows no line, and `defects`
  finds no crack, so it is Unreal-side lighting (commented on #78; it is still labelled lane:buildings).
- **Decisions and lessons.** D69 gets an appended Sand Ridge note. Two lessons: a new hypothesis kind wins on the
  penalty before the fit; `gh` comments with backticks.
- **Checks before the push:**
  - all nine regions rebuilt on the rebased tree;
  - pytest 737 passed, 2 skipped, with `VUCKFIELD_BLENDER` at a missing file; check.py OK;
  - roof_report fit, compare and defects on the pushed code;
  - Blender preview pairs in `previews\a74\pairs\`, main's build against mine.
- **Correction to session 7's Done:** "full pytest before the push" was not quite true. The fixture test went green only
  at f13abb8, and main was never red.

## Next
1. The Unreal check of ecc84ce. Close #72 on PASS. #74 stays open for its two leftovers, unless #77 settles the
   garages' east arm.
2. #79 (ledges from ordinary wings) and #77 (the free wing), measured town-wide together: both are about which set
   wins. Then #41's remainder (needs `tools/outline_sheet.py` and an eye), #47, #59, #8, #30.

Helpers in the scratchpad `b8\` (may be gone):
- **Fitting and comparing:** `fitall.sh TAG CODE` (roof_report fit of nine regions from a code copy), `run.py`, `moved.py A B`.
- **Inputs:** `rb.py` (region inputs before the join, cached as rb5_*.pkl); `main\rb.py` (main's inputs after the join).
- **Probes:** `show.py REGION ID` (CODE=dir: outline and wings in the building's frame); `probe.py` (SETS=... forces sets
  into the finalists); `recheck.py`, `defects_some.py`, `ridgeband.py`, `syn74b.py`, `where.py`.
- **Fits:** `fit_head.json` (97465c3), `fit_rf.json` (the pushed code), `fit_x74ra.json` (#77's experiment).

Lane venv: `pipeline\.venv\Scripts\python -I`. For previews, ask main for a GPU slot; render befores with
`--build c:\source\vuckfield\build`.

## Blocked / waiting on user
- #8: does The Highlands read as the pub? Unreal PASS on f427253 (pair `buildings-d50-f427253\01`).
- Lion Mews' alternating ridges (#71, `roofs-71-69-f13abb8\` 07-08): do they look right?
