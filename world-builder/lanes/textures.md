# Lane: textures

Last updated: 2026-12-08 (session 1 end)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned) and `tools/fetch_textures.py`, which surface gets
which texture (walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials
(`glb.name_images`) and UV scale (shared with care: meshes.py, glb.py, build.py). Not owned: building geometry
(buildings lane), `unreal/` (unreal lane; ask for material-graph changes through the coordinator).
Queue: `gh issue list --label lane:textures`.

## Now
- #76 batch 1, walls (D76): pushed as 3069c77; the unreal lane's full check is next (UNVERIFIED in Unreal until it
  PASSes; how it LOOKS is the owner's, from its pairs). Then #83 + #80 + #84 as one walls batch.
- The sets live in `data/cache/textures/` (shared). A fresh cache: `pipeline\.venv\Scripts\python -I
  pipeline/tools/fetch_textures.py`. Without them a build is procedural (CI); `VUCKFIELD_PHOTOS=0` forces that.

## Done this session
- Survey (2026-12-08): glTF normal and metallic-roughness maps survive Interchange as they are (UE 5.8 source:
  TC_Normalmap with the green flipped, ORM linear, MikkTSpace tangents); no `unreal/` change. The unreal lane added a
  check (`wip/unreal-normals`, lands before #76): a slot whose glb material has T_x_N must use it.
- #76 batch 1 walls (D76): five CC0 sets fetched and pinned; wall tiles resynthesised per bay and storey; glb maps as
  JPEG. Walls over 6,343 buildings: red brick 47.2 %, buff 15.4, white render 12.2, tile-hung 10.9, cream 7.7,
  weatherboarded 6.5. Touching house pairs with two walls: 26 of 2,067 (1.3 %), 0 within a group. Cost:
  buildings.glb 31.5 -> 159.4 MB over 9 regions (about +14 MB each), build 1,420 -> 1,598 s. Two reviewer rounds
  (FAIL, PASS-WITH-NOTES, FAIL on semis; all fixed) and a coordinator review: four-storey clad facades, long boards,
  warmer red brick, wall groups by ridge, cladding by highest eaves at most 6.0 m.
- Blender previews (`tools/render_glb.py`, D71): `previews/t76c-after/pairs` (6 clad houses), `t76d-after/pairs`
  (the unreal lane's 7 w76 cameras). Opened #80 (wall UVs at a fixed metric scale) and #83 (below-floor wall).

## Next
1. #76: read the unreal lane's check of 3069c77 (normal and ORM maps used, mirrored tiling, import time) and its pairs;
   close #76 on a PASS with the owner's look. A FAIL there comes first.
2. One walls batch: #83 (p1, cut facades at the floor in `roofs._wall_bands`; buildings lane reviews the door notch),
   #80 (fixed metric wall UVs, windows centred), #84 (tile-hanging courses, weatherboard paint, clad houses' short
   walls brick below the first floor). Scripts that helped: scratchpad `clad_cams.py` (sight-tested eye-height
   cameras on clad walls, via unreal/Scripts/pick_cameras.py's Window), `render_glb.py --pair --side`.
3. Batch 2, roofs: clay plain tiles (roof_3 fetched; Poly Haven roof_tiles, ceramic_roof_01), slate (roof_slates_03),
   felt; ridge tiles. Then ground (grass, verges), roads and paving (tarmac wear, markings).

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs.
- Wall shares (D76) are a draw by building kind: OSM has no wall or age tags in Uckfield. EPC construction age bands
  (by UPRN, which 5,512 buildings carry) would let age decide; they need a registered download. Owner: worth it?
