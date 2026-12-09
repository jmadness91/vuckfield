# Lane: textures

Last updated: 2026-12-09 (session 3)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned) and `tools/fetch_textures.py`, which surface gets
which texture (walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials
(`glb.name_images`) and UV scale (shared with care: meshes.py, glb.py, build.py, roofs._wall_bands). Not owned:
building geometry (buildings lane), `unreal/` (unreal lane; ask for material-graph changes through the coordinator).
Queue: `gh issue list --label lane:textures`.

## Now
- Walls batch 2 (#80 #83 #84, D81) and #88 (D82), pushed in one commit: UNVERIFIED in Unreal; the coordinator
  schedules one check for both. Befores on d01a57c: `experiments\before-80-83-84-d01a57c\` (11 cameras). Blender pairs:
  - `previews\t80-after\pairs\` (those 11 cameras);
  - `t80x-after\pairs\` (the possible garages; 460995726);
  - `t80y-after\pairs\` (3 Shepherds Way).

## Done this session
- #76 closed: Unreal PASS on 3069c77 plus the owner's look (2026-12-09): the bricks and cladding read as Uckfield; a 17 %
  clad share is right; course height may differ between buildings, never within one; EPC age bands: hold off.
- Batch 2, D81:
  - #83: facades cut at the floor.
  - #80: 3 m bays centred on runs; one storey per building, chosen over all wings (`_building_storey`); a door to
    its run's bay that holds it, drawn alone at a storey of its own (2.5 m at least), plain wall round it;
    shopfronts keep whole bays per piece.
  - The floor follows the drawn door both ways (D74's wording; town agreed).
  - #84c clad houses brick below the first floor; #84a/b tile-hanging clay-red, weatherboard painted; the storey seam
    (`photos._joints`).
- #88, D82: no window drawn where the ground along its wall stands over its sill.
- Two reviewer FAILs, both fixed:
  - first: shopfronts cut, rows lost, short and floating doors, closure untested, a stale test;
  - second: strips left at joints, window parts round the door.
- Buildings: PASS-with-notes, including the 16 doors moved onto another wing in line. Numbers: D81, D82.
- Measure scripts are on branch `wip/textures-83-80-84` (`wip-textures/`: capture, measure2, compare2, tiles84).
  - Captured building_meshes inputs, 2-3 min a region, make a rule change a minutes-long measure over 9 regions.

## Next
1. The Unreal check of D81 + D82 (coordinator) and the owner's look at its pairs.
   - The two possible garages (nursery-lane 449273787, town-centre 439592136) read as house fronts in Blender
     (`t80x-after`). If Unreal shows otherwise, buildings' guard: move a door onto another wing only if that wing's
     eave is within ~0.5 m of its own.
   - Close #80 #83 #84 #88 on a PASS plus the owner's look.
2. Batch 3, roofs: clay plain tiles (roof_3; Poly Haven roof_tiles, ceramic_roof_01), slate (roof_slates_03), felt,
   ridge tiles. Then ground (grass, verges), roads and paving (tarmac wear, markings).
   - CC0 only, checksum-pinned in photos.py, attributed in sources.md; read downloads with `python -I`.
3. #93 (p3): hairline seams, doors whose floor flips, porches' own storey, partial windows by lone door pieces.

## Known, not fixed (D81, D82; #93)
- 41 buildings keep a porch with a storey of its own. 19 doors are under 1.71 m (capped by a low eave).
- Perpends offset at joints between in-line wings with different rows of windows (by design).
- Hairline cracks totalling 0.5 m in 15 buildings.
- Doors whose floor flips between two bays: the worst is 0.41 m over its ground.
- Clad walls standing on a lower roof stay clad below the first floor (33 m^2).
- #88 doesn't judge facades over a shop band.

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs.
- A thin painted shadow (KICK_M) at the foot of tile-hanging on facades, not on plain walls: keep it? (owner)
