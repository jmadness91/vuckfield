Review brief, #100 (textures lane, session 12)

Lane: textures. Issue: #100 (roof-cap leftovers of #95; read it: `gh issue view 100`). The code is the textures lane's
cap code on the buildings lane's roofs (`pipeline/vuckfield/roofs.py`: `_beside`, `_creases`, `_mitred`, `_caps`), so
review it also from the buildings lane's point of view: `roofs.crease_length` (sum of `_creases`) is read by
`meshes.shared_roofs` (the SHARED_CREASE_M test, manifest `roof_shared` / `refused_creases`).

Diff: `git -C c:\source\vuckfield-textures diff origin/main..wip/textures-100 -- pipeline` (origin/main is 31b95c1;
the WIP branch is the worktree's HEAD). Files: `pipeline/vuckfield/roofs.py`, `pipeline/tests/test_roof_covers.py`
(the "#100" section at its end, and one added assertion in the existing neck test).

Done when (from the issue), by the #95 reviews' measures: no cap on a change of pitch over 2 m in all; one-sided
under 5 m; apex notches closed; no more ridge uncapped than now.

What I measured (scratchpad folder, all paths absolute):
  SP = C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s12
- `SP\main\` is a `git archive` of origin/main 31b95c1. Its `data\cache` is a JUNCTION to the main checkout's cache:
  never delete through it (no `rm -rf` on SP\main).
- `SP\capmain\*.pkl`: captured `building_meshes` inputs of all 11 regions, from SP\main's code.
- `SP\m\capm.py` / `capm_all.py`: per building, every capped building through a code root's `roofs.ridge_caps`;
  apex length, kinds (ridge/break/valley/other/edge judged 3 cm either side on the drawn faces), one-sided, open edges
  (buildings' analyse2 rule), float (cap vertices more than CAP_RISE + 1 cm over the roof). `cmp.py` and `top.py`
  compare and rank.
- Results: `SP\cmain\` (main's code) and `SP\cnew\` (the change), totals in `SP\cmain.log` / `SP\cnew.log`.
- `SP\capsh\` (when present): captured `meshes.shared_roofs` inputs; `SP\m\capshared.py --run <code root> SP\capsh
  <out>` runs them through a code root and saves the returned roofs and stats.
- `SP\spec100.py`: my 17 mutants for `world-builder/mutate.py` (TESTS: test_roof_covers.py -k "not built_roofs").
- Earlier measures (12-11 captures, 10 regions): one-sided 13.73 -> 0.0 m, break 24.85 -> 0.12 m, open edges 74.96 m
  on 194 buildings -> 29.54 m on 129, ridge (capm kind) 65,419.5 -> 65,391.4 m (39.7 m lost, 11.6 m gained), cap
  faces +0.7 %.

Baseline build: none of mine is on 31b95c1 yet. The unreal lane's check build (`c:\source\vuckfield-unreal\build`,
run-31b95c1) is main's build at the same sha: read only. My gate build comes later; the glb measures
(`SP\m\glbmeasures.py <root> <out>`: the s4 reviewer's kinds4, onesided and missing.py over every region's
buildings.glb) will run on both.

Please:
1. Read the diff adversarially: correctness of `_beside` (the highest slope covering a point; past the outline the
   own plane carried), the run splitting in `_creases` (ends kept when a run reaches a segment's end), `_mitred`'s
   tiny-segment handling (indices, a line that starts or ends with a tiny segment, a line of only tiny segments), the
   both-or-neither rule (`long_` keyed on rounded points: `_key`), and the step faces (`across`, which way they face,
   whether one can be drawn twice or inside another band).
2. Buildings' view: does the change of `_creases` move `crease_length` so that `shared_roofs` decides differently?
   (I am capturing its inputs to compare; tell me if you see a reason it must or must not.)
3. Run the mutation check on the new tests: `python world-builder/mutate.py SP\spec100.py` from
   `c:\source\vuckfield-textures` with that worktree's `pipeline\.venv\Scripts\python -I`, plus any mutants you think
   I missed (your own spec file in your own scratch folder). The PC is shared: an Unreal check is running now (to
   about 17:00-17:15). Do the reading first; start the mutation run only once `tasklist` shows no UnrealEditor.exe
   (or, if it still runs when you are ready, with one process at most, below normal priority). Never Blender.
4. Verdict: PASS / PASS-WITH-NOTES / FAIL, with what to fix.
Rules: read-only on every worktree; scratch only in `SP\review\` (create it); scripts through the Write tool, run with
`python -I`; tests with VUCKFIELD_BLENDER=C:\nonexistent\blender.exe.
