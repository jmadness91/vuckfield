# Lane: textures

Last updated: 2026-12-08
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, the texture sets, which surface gets which texture (walls by building kind and
age, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials and UV scale (shared with care:
meshes.py, glb.py). Not owned: building geometry (buildings lane), `unreal/` (unreal lane; ask for material-graph
changes through the coordinator). Queue: `gh issue list --label lane:textures`.

## Now
- New lane (D70, 2026-12-08). The owner chose photographic CC0 textures (ambientCG, Poly Haven) over improving the
  procedural ones. Today every surface is one 256 px procedural tile from `textures.py`, base colour only.

## Done this session
- (none yet)

## Next
1. Survey: what `textures.py` makes, where each texture is used (meshes, glb materials, UV scale), and how a
   texture reaches Unreal (glb -> Interchange; `vuckfield_ue._measure_materials` checks every slot shows its
   texture). Decide how normal and roughness maps go into the glb, and whether Interchange imports them.
2. The plumbing, as a decision: download and cache (`data/cache/textures/`, `python -I`, its own directory per
   download), resize to 1K-2K, the CI path (seed it, or keep the procedural texture as the fallback), sources.md.
3. Batch 1, walls: red and buff brick, white and cream render, Sussex tile-hanging and weatherboarding where
   OSM or the building's kind and age suggest them; a measure of how many walls take each. One Unreal check.
4. Then roofs (clay tile, slate, felt), ground (grass, verges), roads and paving (tarmac wear, markings), each a
   batch with its own check and owner pairs.

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs.
