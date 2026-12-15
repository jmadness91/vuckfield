Review, textures lane, issue #171 (D171.1, drafted): `landuse=recreation_ground` is the town, as
`leisure=recreation_ground` already is. Review it from textures' view (the ground's colour and grass channel) and from
town's (an untagged path across such a ground turns sealed: `streets.paved_by` reads `Ground.in_town`, #127; town also
reviews the paths on #171).

Read first: `gh issue view 171 --comments` (the issue, textures' s17 comment and my s18 comment 7734294393 with the
path list). D171.1's draft: C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s18\d171.md
(PATHS171 and TOWNSAYS are placeholders still).

Diff: `git -C c:\source\vuckfield-textures diff e96432d 445466e` (two commits on main e96432d: e422ef0 the tag, its test
and the camera file; 445466e two more cameras). Ignore 7ffc96b on top (#159's follow-up, reviewed separately later).
Worktree: c:\source\vuckfield-textures (do not edit it, do not build in it). Lane python:
c:\source\vuckfield-textures\pipeline\.venv\Scripts\python -I.

Builds:
- Baseline, main e96432d, all 11 regions: c:\source\vuckfield-textures\build\regions\ (built 11:45-12:02 today).
- The change, all 11 regions built from e0522ff (the same pipeline as 445466e) in an archive copy, cache junctioned,
  photos on: C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s18\pv\build\regions\
  Its pipeline: ...\textures-s18\pv\pipeline. Run tests there with PYTHONPATH set to it, cwd in it, and
  VUCKFIELD_TEST_BUILD=0 (or pytest builds whatever it thinks unbuilt) and VUCKFIELD_BLENDER=C:\nonexistent\blender.exe.
- Do not touch ...\textures-s18\pv2 (another build of mine). Your own scratch: ...\scratchpad\rv171\.

My measures (scripts in ...\textures-s18\): measure171.py (terrain colour, grass, roads.glb materials inside each
ground), paths171.py (where roads.glb's material changed, and the nearest way), reach171.py (which regions each ground
reaches). Results in m171-a.txt, m171-b.txt, m171-c.txt. In short:
- Terrain vertices changed only within 60 m of a ground, in west-park, harlands, ridgewood, hempstead, forge-rise,
  new-town, new-barn-lane, ringles-cross (1 vertex); none in nursery-lane (its manifest equal to main's).
- Inside each ground: albedo from pasture-meadow (84-93, 110-113, 54-57) to the lawn's (80-83, 110-113, 53-55);
  grass length v 0.33-0.82 -> 0.14-0.16; density u and bare vertices unchanged.
- roads.glb: only M_path -> M_footway: forge-rise 998.6 m2, new-town 110.4, new-barn-lane 53.9, hempstead 52.0,
  harlands 34.2; nothing else.
- Mutation: ...\textures-s18\mut171.py, 2 of 2 killed (mutate.py, test_ground.py).
- Blender pairs: ...\textures-s18\r171\after\<region>\pairs\*.jpg (main above, the change below).
- Camera file: world-builder\cameras\171-recreation-grounds.json, 7 views; `cameras.py check` moves rec-victoria
  10 deg (a hedge) and rec-harlands 20 deg (a rise).

Time limits (the PC is shared): an Unreal -Full launches at 12:40 today. From 12:25 do not start a full pytest or a
build above --jobs 1; from 12:40 until the check ends (about 13:25) no Blender. mutate.py over test_ground.py (about
1 min a run) and targeted pytest files in the copy are fine at any time.

Please check, among anything else you find:
- That nothing but the grounds' neighbourhoods changed: every other glb byte-identical or equal in what it draws, in
  all 11 regions; the seams (`test_seams_share_their_ground_colour_and_grass`, and the streets' seam tests) on the copy.
- Whether any `landuse=recreation_ground` area should not be the town's lawn (look at all 9), and whether
  `in_town`'s softened share reaching paths beside a ground (FP 12, FP 33: 9-34 m2) is a problem for textures.
- The test: does it pin what D171.1 claims (cover, in_town, mown grass, cover_at), in both taggings? Your own mutants.
- D171.1's draft: claims against the numbers.
Report PASS / PASS-WITH-NOTES / FAIL with findings numbered.
