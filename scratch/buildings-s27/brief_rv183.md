Review for the buildings lane: #183 (D183.1), a pipeline and visual change. Verdict PASS / PASS-WITH-NOTES / FAIL.

## The change
`wip/buildings-183` (commits 93b03f3..d4d1ede over main's 4250feb; main has moved since: docs, and town's #177 at
3f618d2, which I rebase onto before the gate). Diff: `git -C c:\source\vuckfield-buildings diff 4250feb d4d1ede`
(pipeline/vuckfield/roofs.py,
pipeline/tests/test_roofs.py, world-builder/cameras/183-roofs-read-where-they-stand.json,
world-builder/memory/decisions.md + decisions-index.md + lessons.md).
`roofs._local_offset` (where each roof's LIDAR is read) now searches REACH_M (3 m) round its centre when its 1 m
search leaves the footprint under REACH_COVER (0.9) and at least REACH_FROM (0.5) over raised ground, with some of its
best shifts on the search's edge; it takes the reach's plateau centre if that covers REACH_COVER and REACH_GAIN (0.1)
more than the 1 m search. Read D183.1 at the end of `world-builder/memory/decisions.md` (in the worktree) and issue
#183 (`gh issue view 183 --comments`). It came from unreal's CHECK on #153's view 08 (Maltmead Cottage, town-centre
676049742). The reach's own cover condition (653e121) came late: the first version read a barn at Budletts
(618008919) into its conifers.

## Builds and measures (all in my scratch folder, S = C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\buildings-s27)
- Baseline: `S\base_quick\regions\<id>\` (manifest.json, buildings.glb, inputs.json, terrain.glb, roads.glb,
  cars.json), copied from the -Quick's build on 3d87dc9 (code hash 7d13b0d2e53f8509 = main's pipeline at 4250feb).
  The full baseline build is `c:\source\vuckfield-unreal\build` (identical for the regions I compared; read only, it
  is the unreal lane's: never write there; it may be rebuilt by that lane after 16:30).
- After: `S\arc183b\build\regions\<id>\`, an archive copy of 8e192e5 built with `build all --jobs 1` (log
  `S\build183b.log`), then 653e121's roofs.py copied in and town-centre, budletts, harlands and ringles-cross rebuilt
  (`S\rebuild4.sh`, `S\build183c.txt`; the other 7 regions have no roof the cover guard changes, by the roof lists
  below). The copy's `data\cache` is a junction to the shared cache: never delete or write in it.
- Whole-town roof fits: `S\rr_before.json` (main's code, `S\main4250`), `S\rr_after2.json` (8e192e5) and
  `S\rr_after3.json` (rr_after2 with the 8 roofs the cover guard refuses put back to main's; 653e121 only refuses).
  Diffs `S\rr_diff3.txt` (80 roofs), `S\edge_split.txt` (per roof: near/far cover, read point, rms before and after;
  written for 8e192e5, so 8 of its rows are now refused: those with far under 0.90), `S\farval.txt` (unrounded
  near/far for the newly fitted roofs of the first version and borderline ones).
- Built comparison: `S\glb_diff.py` (which buildings' vertices changed, per region; my runs `S\gd_*.json` were on
  8e192e5's build), `S\one_bld.py` (one building's vertices by material). hempstead 436448003 changes only as the
  semi partner of 436448162 (#96 shared gable).
- Previews (Blender, fast): `S\look_before\`, `S\look_after\pairs\*.jpg` (before = unreal's build, after = arc183b at
  8e192e5; the town-centre, budletts, harlands and ringles-cross ones predate the cover guard).
- Mutation: `S\spec183.py`, 21 of 21 killed with `world-builder/mutate.py` over tests/test_roofs.py (`S\mut183b.txt`).
  The real-data tests in test_roofs/test_wings were run directly on the cache (`S\run_real.sh`, `S\run_real.txt`:
  13 PASS), since every region's build in the worktree is stale and they skip.

## What to check (beyond your usual steps)
1. The built result against the baseline, every region, once `S\build183c.txt` lists all four regions with exit 0:
   which buildings' geometry changed and whether each is a roof D183.1 reads elsewhere (rr_diff3) or a neighbour
   moved through shared gables (#96 `meshes.shared_roofs`), wall or roof material groups (D60, D63), storeys (#80),
   doors or steps. None newly fitted or lost.
2. The 5 roofs that still fit worse (rr_after3 against rr_before; `S\edge_split.txt` rows with far >= 0.90):
   whether any reads a tree or a neighbour's roof. French's Fancy Dress (town-centre 432450005) loses two shopfronts;
   I record it and leave a fit-based guard for later (D183.1): say if you think it must block the push.
3. From the textures lane's point of view: the ridge caps (`roofs.ridge_caps`, `_creases`, `_caps`) on the changed
   roofs, and `meshes.shared_roofs`' SHARED_CREASE_M refusals (manifest `roof_shared`, before against after).
4. The camera file: `python -I unreal\Scripts\cameras.py check world-builder\cameras\183-roofs-read-where-they-stand.json`
   run from `S\arc183b` (it has the file; it checks against that copy's build/). Each note against what the pair
   shows.
5. Mutation: re-run or extend my spec in your own folder (`S\..\reviewer-buildings-183\`); the real-data tests
   (`test_maltmead_cottage_is_read_where_it_stands_a_gable`, the Sawmill Close assertion in
   `test_ridgewoods_homes_standing_in_the_old_sawmills_sheds_take_the_default_roof`) skip in mutate.py's copy; they
   can be called directly with `S\run_one.py <checkout> test_roofs <function>` (it ignores skip marks; it reads the
   cache only).

## Rules for this run
- No Unreal check is running now (`python world-builder/pushq.py status` says what may run beside one; if one starts,
  build nothing above `--jobs 1`, targeted tests only, no Blender). The textures lane holds the push turn and is
  building its gate: keep your own load light (no full pytest; at most one build process).
- Any pytest in a copy or scratch worktree: always with `VUCKFIELD_TEST_BUILD=0` and
  `VUCKFIELD_BLENDER=C:\nonexistent\blender.exe` (the conftest otherwise builds every unbuilt region).
- Never edit, commit or push in `c:\source\vuckfield-buildings`; scratch only in your own folder. Never touch another
  lane's worktree or build/ (reading the unreal build is fine).
- Python: `c:\source\vuckfield-buildings\pipeline\.venv\Scripts\python -I`; scripts through the Write tool, never
  heredocs. In a copy, run `python -m vuckfield` without `-I` from its `pipeline` folder and check
  `vuckfield.__file__`.
- Report the verdict with each finding's evidence (file, numbers), and say which views you looked at.
