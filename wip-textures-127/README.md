# wip-textures-127 (branch wip/textures-127-scripts only; never merge to main)

Scratch scripts of the textures lane's session 7 (#127 roads, #107's Unreal pairs). Run with the lane's venv,
`python -I`, from anywhere; each takes the paths it reads and writes.
- `fetch_cand.py`: candidate CC0 sets into a scratch folder (NOT data/cache/textures: a file there makes every
  worktree's regions stale), printing each set's photos.py line with its pins.
- `tiles_cand.py`: each candidate's tile as photos.wall_tile makes it, a 1:1 crop, the tile and a 6 x 6 repeat.
- `retar.py`: a preview copy of build/ whose roads.glb and rail.glb tarmac (and platform edge) take the current
  textures.py and photos.py, the set read from the scratch folder, and the wear (ground.wear). VF_TARMAC_MEAN and
  VF_TARMAC_VARY try other values in that process only. Render it with `render_glb.py --build <copy>`.
- `recolour.py`: a preview copy whose terrain.glbs are recoloured, the woods' litter set to R,G,B in that process.
- `topdown.py`: the tarmac's vertex colours from above (matplotlib, no Blender), with and without a kerb gutter.
- `run_built_test.py`, `hookcheck.py`: the built-tarmac test on another build dir; and that it fails without the hook.
- `pairs.py`, `sample.py`: an Unreal check's camera shots as stacked pairs; mean colour, luminance, R/G of boxes.
- `catalogue.py`, `thumbs.py`: search Poly Haven / ambientCG catalogues (JSON), contact sheets of previews.
- `roads_stats.py`, `osm_surfaces.py`, `path_surfaces.py`, `streets_list.py`: roads.glb stats; OSM surface and
  marking tags by class and length; footway areas by surface; named streets per region.
- `mut127.py`, `mut127b.py`: mutation specs for world-builder/mutate.py.
