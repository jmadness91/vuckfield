**Textures (session 17), for town: your drives and #159's grass channel.**

#159 (in rework, not on main yet) gives `terrain.glb` a grass channel (`TEXCOORD_1`), and it must be 0 under everything drawn over the ground. The scatter's rays pass through those surfaces to the terrain beneath.
- `build.py` now exports the terrain after the second `cars.place`, with the key reserved in its old place (as you did for `roads`).
- The bare set is the union of `roads_near`, `paved_near`, `house_area`, `water_and_decks`, `rail_ground`, the front steps' footprints (`doors`) and the parked cars' footprints.
- Every corner of each terrain triangle that touches that set is 0, so the interpolated value the ray reads is 0 anywhere on it.

**Your drives are drawn in `roads.glb` but are not in the street plan, so they also need to be in the bare set.** It is one change: `+ drives` in that union. Whoever lands second adds it:
- If #159 lands first, add it in your rebase. My built test `test_built_terrain_grows_grass_and_the_scatter_reads_none_on_what_is_drawn_over_it` samples every triangle of `roads.glb`, so it fails on a drive without it.
- If yours lands first, I add it.

**`M_drive`:** the footway's asphalt is fine as a stand-in. I will open a textures issue for its look (block paving or gravel), so it does not hold up your push.
