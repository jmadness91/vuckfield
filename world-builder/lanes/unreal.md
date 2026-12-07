# Lane: unreal

Last updated: 2026-12-07
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/check_plan.py`, `Scripts/experiment.ps1`,
`Scripts/compare_shots.py`; and `pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the
only lane that runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Keep main verified in Unreal (D47). After other lanes push: rebase, then run `unreal\Scripts\build_headless.ps1
  -Changed`. It re-checks only regions whose outputs changed, carries the rest over, and rebuilds the world with every
  world walk; if nothing changed, no editor starts.
  - Use `-Rebuild` for the full check. Any change to `unreal/` code makes `-Changed` full by itself.
  - Look at the screenshots and record the verdict in STATE.md's "Unreal check": which regions were re-checked,
    which were carried over, and from which commit (the run prints both; `unreal\Saved\Vuckfield\verified.json` is
    the record).
  - Send the owner before/after pairs of what changed. Keep the last run's `screenshots\` aside first
    (`before-<sha>\`); to find the changed views, compare luma per shot (mean > 0.6 of 255; renders repeat to 0.2).
  - Wait for a run by the editor's exit or the script's `end` line, not by `automation.json`.
- The owner opens the editor from this folder (`unreal\Vuckfield.uproject`) to see the latest verified world.

## Done this session
- Unreal checks, all AUTOMATION PASS:
  - 316b726: ringles-cross joined; full; 33 min in Unreal + 9 min pipeline.
  - 29615e0: #18 outlines, station platform #10, #39, hempstead alone, D47 itself; full; 32.6 + 4.3 min; the world
    level was built in 13 s (it took 4.9 min before).
  - 33479c1: D48/D49, the first `-Changed` run. All seven regions re-checked (every buildings.glb changed),
    14 imports, 153 reused, 11 legs walked only in the world. 30.2 min against 37 for the full check.
  - Details in STATE.md.
- 316b726: the automation's own limit raised from 30 to 90 min. The 5-region run had finished 1 s inside it; the
  first 6-region run was stopped before it would have timed out (lesson in lessons.md).
- D47 (29615e0): `-Changed`, `check_plan.py` (pipeline / plan / begin / record), import reuse by mesh path, pipeline
  builds 3 at a time, 23 new tests. Reviewer: FAIL, fixed; re-review PASS-WITH-UNVERIFIED. The Unreal side is now
  proven: a full run, then a `-Changed` run (above).
- The town lane's ringles-cross checklist, judged from shots and 8 custom cameras (`experiments\checklist-316b726\`,
  `uck-seam-316b726\`). Owner's pairs: `pairs\ringles-cross-join\` (4) and `pairs\station-and-outlines-29615e0\` (3+).
- Issues opened: #46 (town: the pub hidden in its viewpoint), #47 (buildings: Holy Cross lost its paved forecourt).

## Next
1. The Unreal check whenever main has output-changing commits: `-Changed`. Hempstead joining the world is next from
   the town lane: it changes its neighbours' aprons, so expect several regions re-checked.
2. #38, the horizon sliver: plainly visible in every aerial, e.g. `world\ringles-cross--aerial.png`. #33 needs a fresh
   folder to reproduce (an empty `Content\Vuckfield`); the likely fix is to re-save or recompile GM_Vuckfield after
   setting its pawn class on the CDO. Leave #16 alone (the owner's call, #27).
3. D36 left open which consumer of the distance fields made #29's smudges: one experiment.

## Blocked / waiting on user
- #13, the M1 exit test (Street View at three viewpoints), needs the owner's eye.
- How the town LOOKS is unverified until the owner has seen the pairs (STATE.md, Owner asks) or walked the world.
