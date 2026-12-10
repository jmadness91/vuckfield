# Lane: textures

Last updated: 2026-12-10 (session 7)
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
- #127 step 1 (D127.1) pushed as ba8671f: tarmac a photographed asphalt (ambientCG Asphalt015, in data/cache since
  16:46), mean (84, 84, 83), worn per vertex by place (1 to 0.6, patches 4-60 m). UNVERIFIED in Unreal (cameras
  `world-builder/cameras/127-tarmac.json`, 7 views). Steps 2-4 of #127's plan (its comment of 2026-12-10) need the
  town lane: the split of `Streets.paved` by OSM surface, the markings' geometry; #134 (town): paths kerbed paving.

## Done this session
- #127 planned on the issue: Uckfield's footways are asphalt (sidewalks tagged 5.0 km asphalt, 0.24 km slabs), 11.5 km
  of paths unsealed and 27.8 km untagged, markings by `lanes`/class, per-street UVs only for flags. Step 1 previewed
  in Blender (session scratchpad `textures-s7\r127\final\pairs\`; (100, 100, 98) drew roads as light as the paving),
  reviewed (round 1 FAIL on tests: the photo path and the build hook unguarded; round 2 PASS-WITH-NOTES, fixed; 24
  mutants killed), gate: 11 regions built in 10.2 min, 1509 passed. Pushed as ba8671f, UNVERIFIED.
- #107 PASS on b1741ff (-Full) and closed: shade brown, not black (Unreal +55-60 % at Boothland Wood). Sunlit litter
  reads orange (18 % lighter than the lawn); one tint cannot fix sun without greying shade (Blender tries
  (124, 100, 66), (132, 100, 60)): the owner's choice on #114 (keep / duller / a litter texture of its own).
- #135 looked at (not fixed): not BLAS threads, not memory layout; 610 channel values sit within 1e-4 of a rounding
  edge. Scripts: branch `wip/textures-127-scripts` (`wip-textures-127/`: retar.py, recolour.py, topdown.py, ...).

## Next
1. The next check's pairs of `127-tarmac.json`: asphalt darker than the paving, patches from the air, the platform one
   grey. Too light or dark in Unreal: TARMAC_MEAN (photos.py).
2. #127 step 2 when town agrees the split (footway asphalt = ambientCG Asphalt031, flags = Poly Haven
   concrete_pavement_02, paths = gravel_ground_01, a kerb material on the pavement's skirt); then steps 3 and 4.
3. #135 (round the maps so a 1-ulp wobble cannot flip a level), #106, #125, #100, #93.
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.

## Known, not fixed
- Ground: the outer ring's grass is 4x larger (invisible past 5 km); the surround has no woods or fields of its own;
  the regions fade to countryside over the last 30 m at the world's edge. `build changed` does not rebuild the
  surround: after a ground change, `python -m vuckfield surround` (30 s; an old surround draws the same).
- #107: brown litter patches under single trees in a clearing are rough grass now; sunlit litter reads orange (#114).
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots; about 1 % of open eave
  length starts mid-course; semis' courses step at the party wall (geometry, #106); 423 mortared cap ends. Cap tests
  cannot see closing faces drawn on inner edges (#123 review, N14).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m); 33 m^2 clad below the first floor.

## Blocked / waiting on user
- #114 the ground batch and the woods' floor (Unreal pairs and three options posted 2026-12-10); #112 slate ridges grey or
  red; #113 tile-hanging's painted shadow.
