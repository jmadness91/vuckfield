# wip-textures-ground (branch wip/textures-ground-scripts only; never merge to main)

Scratch scripts of the textures lane's session 5 (ground batch, D92). Run with the lane's venv, `python -I`.
- `recolour.py`: a preview copy of build/ with every terrain.glb re-coloured (and re-textured) by the current ground.py
  and textures.py, and the surround rebuilt, in about 20 s: render it with `render_glb.py --build <copy>` to tune tints
  without a 25-minute rebuild.
- `seams.py` (built glbs), `seam_quick.py` (ground.for_region directly): every seam's vertex colours and UVs.
- `f16_err.py`, `uv_range.py`: float16 rounding of each material's UVs (what Unreal stored before #102).
- `mosaic.py`, `glb_colours.py`: the ground's colours from above (the world, or one built terrain.glb).
- `make_spec.py`: BNG from/look cameras -> world-frame experiment cameras; `measure_ground.py`: sizes, cover shares.
- `catalogue.py`, `sheet.py`, `crop.py`: CC0 catalogue search (Poly Haven, ambientCG JSON), contact sheets, crops.
- `ustrings.py`, `ukey.py`: read the import settings embedded in an Unreal .uasset (bUseFullPrecisionUVs etc.).
- `lowprio_build.py`, `lowprio_pytest.py`: builds and tests at below-normal priority.
