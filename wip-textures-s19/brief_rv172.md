Review, textures lane, issue #172, D172.1 (drafted): the drives' surface. `M_drive` (town's `streets.drive_mesh`, in
roads.glb; its shape #157/#174, its skirt an `M_kerb` edging) changes from the footway's procedural asphalt (town's
stand-in) to a pinned CC0 photo set: ambientCG PavingStones118, red clay pavers in a herringbone at its own 1.75 m,
its mean pulled to (126, 80, 64) in linear light, flattened 0.15 m, 0.6 of its occlusion; a procedural stretcher bond
at that mean without the set. Review it from textures' view AND from town's (it draws on town's drive and its edging:
the split agreed on #174/#172 is town the shape, textures what it wears).

Read first: `gh issue view 172 --comments` and `gh issue view 174 --comments` (the split). D172.1's draft:
C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s19\d172_1.md

Diff: `git -C c:\source\vuckfield-textures diff 9774a26 abb58c1` (branch `wip/textures-159-172` on origin: three #172
commits 96fd5bd, 0ce6c04, abb58c1 (the camera file) on top of #159's D159.2, which another reviewer has; the same
#172 code alone is `wip/textures-172` 834cc74 on main eaeb7c1). Files: pipeline/vuckfield/photos.py, textures.py,
tests/test_textures.py, world-builder/memory/sources.md, world-builder/cameras/172-drive-pavers.json. Do not edit or
build in the worktree c:\source\vuckfield-textures. Lane python: c:\source\vuckfield-textures\pipeline\.venv\Scripts\python -I.

The set is NOT in the shared cache (a file there makes every lane's build stale). It is in
C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s19\tex\ambientcg-PavingStones118\ and in
the copies' own caches below (each copy's data\cache is a folder of junctions to the shared cache's entries, its
textures\ a folder of junctions per set plus a real copy of this set: never rm -rf a copy).

Builds (all built with photos on):
- Baseline, main eaeb7c1, all 11 regions: c:\source\vuckfield-textures\build\regions\
- #172 alone (834cc74's pipeline), nursery-lane only (the only region with drives, 160 m2):
  ...\textures-s19\pv172\build\regions\nursery-lane\ ; pipeline ...\textures-s19\pv172\pipeline
- D159.2 + #172 (0ce6c04's pipeline = abb58c1's), all 11 regions: ...\textures-s19\pvC\build\regions\ (building now:
  wait for "pvbuild done" in ...\textures-s19\pvC.log, about 14:50). D159.2 alone, all 11:
  ...\textures-s19\pv\build\regions\ : pvC against pv isolates #172 over every region.
- Run tests in a copy with PYTHONPATH set to its pipeline, cwd in it, VUCKFIELD_TEST_BUILD=0 and
  VUCKFIELD_BLENDER=C:\nonexistent\blender.exe. Your own scratch: ...\scratchpad\rv172\ . Do not touch var1/var2.

My checks:
- ...\textures-s19\cmp172.py on nursery-lane (main against pv172): only roads.glb's M_drive changes (TEXCOORD_0 and
  its images: T_drive, T_drive_N, T_drive_ORM), and the manifest's roads bytes and textures["drive"]; its UVs times
  1.75 are the world's plan to 8e-6 m, read from the exported file.
- New tests (test_textures.py, `-k drive`): in the worktree 2 pass, the photo one skips; in pv172 (set present) 3 pass.
  `test_textures_tile_seamlessly` passes in pv172 with the set (88 s).
- Mutation: ...\textures-s19\mut172.py, 21 of 21 killed (log mut172.log). Run your own.
- Blender pairs (main above, #172 below): ...\textures-s19\r172\after\pairs\*.jpg ; the photograph's own mean:
  ...\r172\after-photo-mean\pairs\ ; tints tried: ...\r172\var1\pairs (140, 94, 76), ...\r172\var2\pairs (126, 80, 64,
  the one chosen).
- Camera file passes `python -I unreal\Scripts\cameras.py check` (drives-up-the-lane moved 10 deg off a car).

Time limits (the PC is shared): an Unreal -Quick launches at about 15:05 today and runs to about 15:40. From 15:05
until it ends: no build above --jobs 1, no full pytest, no Blender. Targeted pytest files and mutate.py runs are fine.
Do not build regions: use the builds above.

Please check, among anything else you find:
- Town's view: the drive's top, skirt and edging unchanged in geometry and material; the pavers' scale and colour
  beside the kerb units and the pavement; anything in streets.py/cars.py that reads `SPECS["drive"]` or the drive's
  tile (grep the readers of the tile and of "drive").
- Every reader of the changed values (`FLAT`, `SPECS`, `KINDS`, the manifest's `textures`, `glb` naming, the Unreal
  importer's material checks: a photo M_drive now has T_drive_N and T_drive_ORM like M_footway).
- That nothing else changed in any region (pvC against pv), and that the set is pinned, attributed (sources.md) and
  CC0.
- D172.1's draft: every claim against the numbers.
Report PASS / PASS-WITH-NOTES / FAIL with findings numbered.
