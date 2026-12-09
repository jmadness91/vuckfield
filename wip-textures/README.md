# wip-textures (branch wip/textures-83-80-84 only; drop before merging to main)

Scratch scripts for #83 / #80 / #84, run with the lane's venv from `pipeline/`:

- `capture.py <region> <out_dir>`: builds the region into `out_dir` (never `build/`) and pickles
  `meshes.building_meshes`' inputs for buildings.glb to `<out_dir>/<region>.pkl`, then stops (2-3 min a region).
- `measure.py <pkl> [<pipeline dir>]`: runs building_meshes on a capture (with another pipeline copy first on
  sys.path, e.g. `git archive ae5b27e pipeline/vuckfield | tar -x -C <dir>` for the baseline) and prints front doors,
  doors kept low, facade area below v = 0, area by material and storey heights. `VUCKFIELD_PHOTOS=0` makes it fast
  (procedural textures; geometry is the same).
- `crack.py <way id>`: prints every `_wall_bands` call of one nursery-lane complex roof, as
  test_wings.test_region_1_complex_roofs_draw_each_wall_once_without_cracks builds it.
