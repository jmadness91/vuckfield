Re-review, textures lane, issue #159 (D159.1): the terrain's grass channel, reworked after your FAIL (rv159).

Read #159's comments first (`gh issue view 159 --comments`): textures' 7689330136 (the FAIL and the plan) and unreal's
answer (06:08, "do (a) now"). Then review this from unreal's view (the PCG graph reads the channel) and from town's
(the bare set reads town's street plan, houses, water, decks, rail; town's #157 drives will join it).

Diff: `git diff f9847c4..origin/wip/textures-159b` (three commits, 917e97e on top; based on main f9847c4).
Worktree: c:\source\vuckfield-textures (do not edit it, do not build in it). Lane python:
c:\source\vuckfield-textures\pipeline\.venv\Scripts\python -I.

Builds:
- Baseline (main's code, `inputs.json` code hash 4b4bb9f30ece6494): c:\source\vuckfield-textures\build\regions\ (11 regions).
- The change, every region built from the WIP's pipeline in an archive copy (cache junctioned, photos on):
  C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s17\pv\build\regions\
  (its pipeline: ...\textures-s17\pv\pipeline; run tests there with PYTHONPATH set to it and VUCKFIELD_TEST_BUILD=0,
  or pytest builds every region it thinks unbuilt).
- Your own scratch: ...\scratchpad\rv159b\ (rv159's tools are in ...\scratchpad\rv159\: under.py, fix_sim.py).

What changed against rv159's findings:
1. Finding 1 (the ray reads u interpolated over the 2.83 m triangle): the triangle rule. `ground.Ground.grass` zeroes a
   vertex when what is drawn touches `AROUND`, the six terrain triangles round it (cells split SW-NE as
   `meshes.TerrainSurface`), a per-vertex test so a seam's two sides agree. `under.py` on the new west-park: u > 0 on 0
   of every street, path, footway, building, step, landmark and water raster point; roofs' eaves read up to 0.06
   (grass under eaves is meant); hedges 94 % (meant: D159.1 says why).
2. Front steps: `doors`' flight footprints are in the bare set; the terrain is exported after `cars.place` (its `files`
   key reserved in place).
3. Parked cars: their footprints are in the bare set.
4. Values pinned as literals in `test_grass_is_dense...` (GRASS, PASTURE, CROWN_THIN).
5. D159.1's text rewritten (in 917e97e): the triangle rule, the bare set, hedges and eaves not bare, costs, seams, fresh imports.
Also: world.json's `origin_bng` in `inputs.py`'s neighbours part, a CHANGES row in test_inputs (town's #156 note).

Tests: new `test_the_scatter_reads_no_grass_anywhere_on_what_is_drawn_and_the_covers_past_the_triangles_it_touches`
(interpolates over the mesh's own triangles), `test_grass_by_what_is_drawn_needs_the_terrains_cell...`, and the built
`test_built_terrain_grows_grass_and_the_scatter_reads_none_on_what_is_drawn_over_it` (samples every street, water,
rail and road-landmark triangle, every M_paving step, every wall's foot and every car, reads the interpolated u).
My mutation checks: `textures-s17\mut159.py` 25/25 killed (mutate.py); build-wiring mutants `textures-s17\wiremut.sh`
(no steps, no cars, no houses, no streets: each fails the built test on nursery-lane; unbroken passes).

Seams: one pair differs, new-town|town-centre, 2 of 301 seam vertices: a front step 1.6 m from the seam that only
new-town draws. The seam test now excuses exactly such vertices (`_one_sided`: a step or a car one region draws,
within a vertex's reach, bare on that side). Built-copy mutants of the seam and reads tests: `textures-s17\builtmut.py`
(S1 a plain seam vertex differing, S2 the excused vertex grassed on the step's side, R1 grass round the cars: each
fails; unbroken passes).

Coming after this review, not in the diff: town's #157 drives (`wip/town-157-drives`) hold the push turn now. Their
drives are drawn in roads.glb but are not in the street plan, so my rebase adds `drives` to the bare set (one name,
asked on #157 comment 7689589118); the built test reads every roads.glb triangle and so covers it. Buildings' #153 and
#157 wheels are queued too.

Please check, among anything else you find:
- That the triangle rule really gives 0 at every point the ray could hit on drawn ground, including the apron and the
  region's edge vertices; and that a seam's two sides agree in every built pair (`test_seams_share_their_ground_colour_and_grass`
  on the copy). One-sided things (a front step or a car within 2.83 m of a seam) would break that: are there any?
- What the rule costs the grass beside paths and walls (bare share 25.6 -> 32.6 % on west-park), and whether anything
  that should be bare is missing (or present and should not be).
- Every other glb byte-identical to the baseline apart from terrain.glb and the manifest (the build order changed).
- Your own mutants of the new tests.
Report PASS / PASS-WITH-NOTES / FAIL with findings numbered.
