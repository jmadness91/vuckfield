Re-review, textures lane, issue #159, D159.2 (drafted): `build._grass_bare` takes town's `Streets.drawn_near` (the
paving as drawn) in place of `paved_near`, so grass grows on pavement bands the ground is only shaped for. This is the
re-review after rv159c (PASS-WITH-NOTES); its notes are applied in the second commit.

Read first: `gh issue view 159 --comments` (town's comment 7693520354 on `drawn_near`; textures' claim of D159.2;
unreal's D159.3). D159.1 in world-builder\memory\decisions.md (the bare set and its leftovers). D159.2's draft:
C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s19\d159_2.md

Diff: `git -C c:\source\vuckfield-textures diff eaeb7c1 9774a26` (branch `wip/textures-159e` on origin; two commits on
main eaeb7c1: 2e65504 the switch, 9774a26 rv159c's notes: the test sees the box cut, the car off the road). Do not
edit or build in the worktree c:\source\vuckfield-textures (it is on another branch for #172; read the diff from git).
Lane python: c:\source\vuckfield-textures\pipeline\.venv\Scripts\python -I.

Builds:
- Baseline, main eaeb7c1 (same pipeline as e31c700), all 11 regions, current: c:\source\vuckfield-textures\build\regions\
- The change, all 11 regions built from 9774a26 in an archive copy (cache junctioned, photos on):
  C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s19\pv\build\regions\ ; its pipeline
  ...\textures-s19\pv\pipeline. Run tests there with PYTHONPATH set to it, cwd in it, VUCKFIELD_TEST_BUILD=0 and
  VUCKFIELD_BLENDER=C:\nonexistent\blender.exe. Do not touch ...\textures-s19\pvC, pv172 or var1/var2 (other builds of
  mine). Your own scratch: C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\rv159d\

My measures (...\textures-s19\measure159c.py; samefiles.py in ...\textures-s18\):
- 1,007 vertices regain grass (budletts 368, west-park 312, harlands 206, hempstead 85, ridgewood 35, town-centre 1);
  none lost; no other TEXCOORD_1 value changes; only terrain.glb differs in 6 regions; every other file and manifest
  key the same in all 11.
- On the copy: `pytest tests/test_ground.py -k "built or seams_share"`: 26 passed (log ...\textures-s19\pv-built159.log).
- Mutation: ...\textures-s19\mut159c.py (s18's, 7 of 7 killed then). Run your own too.
- The "leftovers" numbers in the draft (15 inside the boxes, 132 at the world's edge) are session 18's count on
  #171's base, not re-measured here: check them if you can on the pv build, or tell me how they read.

Time limits (the PC is shared): an Unreal -Quick launches at about 15:05 today and runs to about 15:40. From 15:05
until it ends: no build above --jobs 1, no full pytest, no Blender. Targeted pytest files and mutate.py over
test_ground.py are fine at any time. Do not build regions at all: use the builds above.

Please check, among anything else you find:
- The rv159c findings are fixed as claimed (the test sees the box cut past E 50, `roads_near`; the car off the road).
- Nothing is grown on what is drawn: the scatter's ray still reads 0 on every drawn triangle (the built test), and
  the seams agree (`test_seams_share_their_ground_colour_and_grass`) on the copy.
- D159.2's draft: every claim against the numbers.
Report PASS / PASS-WITH-NOTES / FAIL with findings numbered.
