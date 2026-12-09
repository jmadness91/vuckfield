# Lane: textures

Last updated: 2026-12-09 (session 4)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned) and `tools/fetch_textures.py`, which surface gets
which texture (walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials
(`glb.name_images`) and UV scale (shared with care: meshes.py, glb.py, build.py, roofs._wall_bands, roofs._roof_uv).
Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs: buildings reviews changes
to them. Not owned: building geometry (buildings lane), `unreal/` (unreal lane; ask for material-graph changes through
the coordinator). Queue: `gh issue list --label lane:textures`.

## Now
- Roofs batch 3 (#95, D87), pushed as e72882f: UNVERIFIED in Unreal, in the coordinator's next check.
  - Befores on 5886c88's level: `experiments\before-95-5886c88\` (10 cameras).
  - Blender pairs on the final build: `previews\t95-final\pairs\` (against main's); `t95-vA\pairs\` (the clay stretch).
  - Close #95 on its PASS plus the owner's look.

## Done this session
- b98b591: the clad-facade test globs `regions/` (forge-rise).
- Walls batch 2 + #88 (D81, D82): Unreal PASS on 57152eb; #80 #83 #84 #88 closed (pairs `walls-80-83-84-5886c88\`).
- #95 (D87), roofs, e72882f:
  - sets: Poly Haven ceramic_roof_01 (clay, drawn 1.4 wide, weathered red-brown), roof_slates_03 (dark blue-grey),
    bitumen (felt); ambientCG CorrugatedSteel005 (sheet, goosewing grey). A roof photo's courses are found below its
    ridge band (`photos._found_joints`, `Kind.span`) and rebuilt one by one;
  - v from each slope's own wing's eave (a whole course at every eave); flat pieces laid along their wing;
  - slopes under 12 deg: felt, or sheet on buildings over 200 m^2 that are no house (68,000 m^2, 112 buildings);
  - ridge and hip caps, their own part (62.1 km on 6,041 buildings), drawn half-round tiles (`textures._ridge`).
  - Reviewer FAIL (uncapped creases, valley caps, smeared felt, a house in sheet), fixed, PASS-with-notes; buildings
    FAIL (half-caps: an undirected crease merge), fixed, PASS-with-notes. Walls and roof triangles as on main.
  - buildings.glb 186.2 -> 220.6 MB over 10 regions; a full build about 20 min.
- #100 (p3) opened: the caps' leftovers.
- Scripts on branch `wip/textures-95-scripts` (`wip-textures-95/`): capture, measure_roofs, variant (preview-only build
  copies with other KINDS), geom_roots + rv_all (the reviewer's measures on geometry from captures), an2_all (buildings'
  review), zview, low-priority build and pytest runners. Captured inputs, 1-2 min a region, make a cap or texture rule
  a minutes-long measure over 10 regions.

## Next
1. The Unreal check that carries #95 and the owner's look at its pairs; close #95 on both.
   - Owner, open: ridges on slate roofs, grey everywhere (now) or red on some (Victorian terraces)?
2. Ground batch (grass, verges), then roads and paving (tarmac wear, markings). For ground: at every outer edge of the
   world the regions' grass, visibly tiling from the air, meets the surround's smoother grass in a straight line
   (`forge-rise-join-5886c88\07`): match the surround's material, or break the tiling up at distance.
3. #100 (p3), #93 (p3).

## Known, not fixed
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots (open cap edges 67.6 m); about
  1 % of open eave length starts mid-course; semis' halves stand 12.5 cm apart at the party wall (median), so their
  courses step there (geometry); 423 buildings have a cap end 5 cm or more inside a higher slope (a mortared end).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m (low eaves); perpends offset at joints
  between in-line wings with different rows of windows (by design); hairline cracks 0.5 m in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m over its ground); clad walls on a lower roof clad below the first
  floor (33 m^2); #88 doesn't judge facades over a shop band.

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs.
- A thin painted shadow (KICK_M) at the foot of tile-hanging on facades, not on plain walls: keep it? (owner)
- Ridges on slate roofs: grey everywhere (now), or red on some? (owner, asked via the coordinator)
