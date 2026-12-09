# Lane: textures

Last updated: 2026-12-09 (session 2 end, paused by the owner)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned) and `tools/fetch_textures.py`, which surface gets
which texture (walls by building kind, roofs' coverings, ground, roads, paving), the PBR maps in the glb materials
(`glb.name_images`) and UV scale (shared with care: meshes.py, glb.py, build.py). Not owned: building geometry
(buildings lane), `unreal/` (unreal lane; ask for material-graph changes through the coordinator).
Queue: `gh issue list --label lane:textures`.

## Now
- #76 batch 1 walls (D76, 3069c77): the unreal lane's full check of it was running at session end (pipeline step
  from 23:34, editor step from about 00:20); verdict, import time and pairs come through the coordinator.
- Walls batch 2 (#83 + #80 + #84), prototype on pushed branch `wip/textures-83-80-84` (ac6094c, bef3c37), NOT on main:
  the coordinator holds `_wall_bands` changes until buildings' #78 (`_clip_band` t clamp, `Part.without_slivers`,
  building_part_groups' return dict) is on main; then rebase the wip branch onto it (expect a conflict at that dict).

## Done this session
- Plan for `_wall_bands` sent to and accepted by the coordinator (buildings warned); prototype on the wip branch:
  - #83: outer facade walls cut at the floor ('plinth' cut): plain wall below, facades/shopfronts/door from the floor;
    door notch kept (foot at the floor, the plinth's top edge takes the door's corners); the door stops DOOR_HEAD_M
    under its facade's top (a notch up to the eaves was a degenerate polygon: the region-1 crack test caught it).
  - #80: u in 3 m bays along runs of collinear outer pieces cut alike (`_frames`; gable halves, extra nodes), windows
    centred (`_bays`: floor(L/3), one more bay overhanging both ends when a margin > 0.8 m would show a window part);
    one storey height per building (`_storey_height`: main wing's eaves / round(e/2.7), within 2.0-3.4 m), each wing's
    facade up to the storeys whose lintel fits (`_facade_top`), plain above; a wing too low for one such storey keeps
    a storey of its own (else 9 doors were lost in new-town). Plain walls share the frame (metres). Door: the run's
    bay nearest its point that holds it whole on its piece (ties to the later bay, as `//` did).
  - #84c: `building_part_groups(clad=True)` returns plain wall below the first floor as 'ground', drawn in brick.
  - Measured on captured inputs vs ae5b27e: front doors new-town 593 = 593, harlands 914 = 914; facade/shopfront/door
    area below v = 0 (non-clad) 88,659 -> 0 and 140,984 -> 0 m^2 (old figure counts whole triangles touching the
    foot). Tests on the wip branch: facades 75, textures 24 (new #84c test), roofs + wings 126, all pass.
  - Storey clamp: a 2.4 m floor would have cut a window row from the buildings whose storeys come out lower (eaves
    over the roof's ground: new-town 115 of 598, harlands 87 of 810; more over a raised floor): hence 2.0-3.4, which
    clamps only single-storey extremes. Course height so varies between buildings (never within one); owner may judge.
- Scripts kept on the wip branch, `wip-textures/` (capture building_meshes inputs to the scratchpad in 2-3 min a
  region; measure doors / below-floor area against a `git archive` baseline; crack debug). Drop before main.

## Next
1. #76: read the check of 3069c77 (normal/ORM maps used, mirrored tiling, import time) and its pairs; close #76 on a
   PASS with the owner's look. A FAIL there comes first.
2. Walls batch 2 on `wip/textures-83-80-84`, once #78 is on main (coordinator says go): rebase; measure over all 9
   regions (doors moved and by how much, #73 sills unburied, door counts, below-floor area 0, clad area below the
   first floor 0, brick scale across joints); add a real-data test (non-clad facade v >= 0 on every built region);
   #84a/b in photos.py (tile-hanging: brighter clay, stronger lap shadow, read at 10-20 m; weatherboard white or
   cream, no green: hue within a few degrees); full build (not during an Unreal editor step); Blender previews with a
   GPU slot (coordinator, after the check) incl. the #73 pairs' cameras 07, 08, 10; reviewer agent + buildings review
   of the door and window moves (send pairs via the coordinator); then push and D-number it (D76 is the last known).
3. Batch 3, roofs: clay plain tiles (roof_3; Poly Haven roof_tiles, ceramic_roof_01), slate (roof_slates_03), felt;
   ridge tiles. Then ground (grass, verges), roads and paving (tarmac wear, markings).

## Blocked / waiting on user
- How each batch LOOKS is the owner's call, from the unreal lane's before/after pairs.
- Wall shares (D76) are a draw by building kind: OSM has no wall or age tags in Uckfield. EPC construction age bands
  (by UPRN, which 5,512 buildings carry) need a registered download with an address-licence caveat. Owner: worth it?
  Also asked (via the coordinator): do the bricks read as Uckfield; is a 17 % clad share right?
