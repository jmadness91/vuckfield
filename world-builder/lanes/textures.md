# Lane: textures

Last updated: 2026-12-10 (session 6)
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
- #107 (D107.1) pushed as b1741ff: UNVERIFIED in Unreal (cameras `world-builder/cameras/107-woods-floor.json`, 7
  views); the coordinator calls the day's -Full on it. Then the roads batch (#127).

## Done this session
- #123 (p1, blocked budletts): `roofs._caps` crashed where a band's clip only touched its slope along a line (a
  GeometryCollection has no boundary). Fixed in 062a687: the outline reads the placed bands' polygons (`_areal`);
  6,385 cap calls in 10 regions identical to main's, budletts builds. Not visual; closed.
- #107 (D107.1): the woods' floor near black in Unreal, sunlit litter sandy by the Uck. Litter only where the canopy
  is dense over 8 m (a tree belt's floor, a wood's edge, single trees in a clearing: rough grass); litter
  (140, 100, 56), as light as a lawn; the grass texture's mean (148, 118, 66) so a tint can be that red; CROWN_SHADE
  not on the litter; a region reads its neighbours' LIDAR past its own (seams exact). Blender pairs (session
  scratchpad, `textures-s6\after107\pairs\`, before main 062a687). Ground away from woods unchanged (0 of 1.5 M
  vertices moved > 1.5 sRGB). Reviewer PASS-WITH-NOTES in 3 rounds, notes fixed. Pushed as b1741ff, UNVERIFIED.
- Opened #127 (the roads and paving batch). Branch `wip/textures-107` is merged (deleted).

## Next
1. The -Full's pairs of `107-woods-floor.json`: is the floor brown with some light, not black (shade luminance in
   Blender 29 -> 38; Unreal drew it ~25 % lighter than Blender)? Judge sunlit litter in woods' gaps (orange from the
   air) and the darker rough grass under crowns at woods' edges. If still too dark: a woodland-floor texture of its
   own (terrain split per material, the town lane's say). If too orange in sun: litter (132, 100, 60) (luminance
   0.143, red over green 1.82, a measured litter's).
2. #127 roads and paving: photographic tarmac with wear, markings, per-street UVs, paving along the kerb. With the
   next edit of textures.py: its comment at :118 ("a door lies whole on its wall piece") is stale since #105.
3. #106 (p3, party-wall roof courses), #125 (cache the texture maps on disk: ~12 CPU-min a full rebuild), #100, #93.
- Scratch files go in the session scratchpad's `textures-s<n>\` folder (D108.6); mutation checks through
  `world-builder/mutate.py`.

## Known, not fixed
- Ground: the outer ring's grass is 4x larger (invisible past 5 km); the surround has no woods or fields of its own;
  the regions fade to countryside over the last 30 m at the world's edge. `build changed` does not rebuild the
  surround: after a ground change, `python -m vuckfield surround` (30 s; an old surround draws the same).
- #107: brown litter patches under single trees in a clearing (#107 called them fine) are rough grass now (#114).
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots; about 1 % of open eave
  length starts mid-course; semis' courses step at the party wall (geometry, #106); 423 mortared cap ends. Cap tests
  cannot see closing faces drawn on inner edges (#123 review, N14).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m); 33 m^2 clad below the first floor.

## Blocked / waiting on user
- #114 the ground batch and the woods' floor (now also: single trees' litter patches gone); #112 slate ridges grey or
  red; #113 tile-hanging's painted shadow.
