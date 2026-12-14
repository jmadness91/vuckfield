## Problem
Town's #157 drives (`wip/town-157-drives`, D157.3) draw each household's hard standing in `roads.glb` as `M_drive`. Its texture is a stand-in: the footway's procedural asphalt (`textures.SPECS["drive"]`, the footway's tile).

English front drives are mostly one of these:
- concrete block paving (herringbone or stretcher bond, grey or brindle);
- tarmac;
- gravel;
- older ones: concrete slabs or two concrete strips.

## Fix
- Choose one look per drive, or a mix by place, as the town's other choices are made (`_pick`).
- Use a CC0 photo set (block paving: ambientCG `PavingStones*`), pinned in `photos.SETS`, with a procedural fallback.
- UVs: planar in the world's phase, as the footway's.
- Mind the scale: blocks are 200 x 100 mm.

## Done when
- `M_drive` is block paving or gravel, not the pavement's asphalt.
- A camera file covers Nursery Lane's drives (town's `157-drives.json` may serve).
- `test_textures_tile_seamlessly` covers the new set.

After town's drives are on main.
