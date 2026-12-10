# Lane: textures

Last updated: 2026-12-10 (session 5)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours) and
`tools/fetch_textures.py`, which surface gets which texture (walls by building kind, roofs' coverings, ground, roads,
paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv).
Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs: buildings reviews changes
to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the coordinator).
Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`, committed
with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- Paused at the owner's request after the ground batch (D92), pushed: UNVERIFIED in Unreal, the first -Quick run's
  content (cameras `world-builder/cameras/ground-batch.json`; befores also in `experiments\before-ground-e72882f\`).

## Done this session
- #95 roofs (D87): Unreal PASS on e72882f; pairs `roofs-95-e72882f\` read right; #95 closed.
- Found that every import stored UVs as float16 (the surround drew one flat colour); the unreal lane fixed it (#102,
  D90). `compact_uv` keeps glb UVs near 0 anyway: roofs and caps within 1 cm in float16 (was 27-40), #104 fixed.
- Ground batch (D92):
  - ambientCG Grass004 (procedural CC0; no CC0 photograph of a green lawn exists), 1.4 m tile, flattened, a third of
    its occlusion; all ground one material, tinted by COLOR_0 (`ground.py`);
  - tints: OSM land cover (own download and neighbours'), town lawn vs countryside pasture/meadow, LIDAR canopy
    (woods' floor only under canopy, clearings rough grass, unmapped copses past the town, crowns shade 12 %), noise;
  - the world's outer edge blends into the surround's countryside: step mean 0.7, max 6 units (was p95 27, max 81);
    seams exact; the surround's outer ring's grass 4x larger (contract UV_MAX);
  - reviewer FAIL (a seam step from an incomplete multipolygon, the edge step, multipolygon buildings, two tests),
    all fixed; re-review: see the commit. terrain.glb 112.6 -> 137.8 MB over 10 regions.
  - Blender pairs `previews\ground\final\pairs\` (10 cameras, against main's `before\`).
- Scripts on branch `wip/textures-ground-scripts` (`wip-textures-ground/`): recolour.py (a preview copy of build/ with
  terrain re-coloured in 20 s, no rebuild: tune tints in minutes), seams.py, f16_err.py, mosaic.py, catalogue.py.

## Next
1. Roads and paving (tarmac wear, markings): first after the pause. Paving and tarmac UVs come from street-wide
   pieces (22-25 cm in float16; fine at full precision): give them per-street UVs while there.
2. The ground batch's Unreal pairs (`ground-batch-<sha>`): colour, the woods' floor under a dense canopy (near black
   in Blender), the edge; then a woodland-floor texture of its own (terrain split per material: town lane's say).
3. #106 (p3, from buildings' #96: roof courses miss at the party walls #96 shares), #100 (p3), #93 (p3).

## Known, not fixed
- Ground: the outer ring's grass is 4x larger (invisible past 5 km); the surround has no woods or fields of its own;
  the regions fade to countryside over the last 30 m at the world's edge, under edge woods' trees too (6 ha of
  woodland floor turned pasture: ringles-cross, west-park, ridgewood); ring 1's skirt UVs at 7,714 of the contract's
  8,192 (a world ~670 m wider needs its uv_scale too). A thin dark line at the world's edge is geometry (as before).
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots; about 1 % of open eave
  length starts mid-course; semis' courses step at the party wall (geometry); 423 mortared cap ends.
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m); 33 m^2 clad below the first floor.

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs (ground: colours, woods).
- A thin painted shadow (KICK_M) at the foot of tile-hanging on facades, not on plain walls: keep it? (owner)
- Ridges on slate roofs: grey everywhere (now), or red on some? (owner, asked via the coordinator)
