# wip-textures-95 (branch wip/textures-95-scripts only; never merge to main)

Scratch scripts of the textures lane's session 4 (roofs batch 3, #95, D87). Run with the lane's venv, `python -I`.
- `capture.py` / `capture_all.sh`: pickle `meshes.building_meshes`' inputs per region (never writes build/).
- `measure_roofs.py`: roof areas by covering and kind, UV checks, cap measures, party-wall course offsets.
- `variant.py`: a preview-only build copy whose buildings.glb uses other `photos.KINDS` (render_glb --build DIR).
- `geom_roots.py`, `rv_all.sh`, `rv_sum.py`, `patch_rv.py`: geometry-only buildings.glb from captures, measured by
  the reviewer's scripts (copied from its review folder with the root from env VROOT).
- `an2_all.py`: buildings' reviewer's analyse2.py over every region (their rv95 pickles).
- `zview.py`, `view_caps2.py`: numpy z-buffer views of cameras or single roofs.
- `lowprio_build.py`, `lowprio_pytest.py`: builds and tests at below-normal priority beside an Unreal check.
