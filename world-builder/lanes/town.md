# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 9 regions joined (new-barn-lane Unreal PASS on bfc138a).
- **UNVERIFIED in Unreal:** #73 (D74, 01a4fd5: every region) and #51/#64 (D75, ada10cd: hempstead, town-centre).
  Befores: the unreal lane's `experiments\before-72-73-74-76-bfc138a\`; Blender pairs of #73 in
  `c:\source\vuckfield-town\previews\t73-after*\pairs\`.

## Done this session (ninth town session, 2026-12-08)
- **#73 part 1 (D74, 01a4fd5):** the ground may rise against a building's wall, by at most 0.5 m
  (`streets.WALL_RISE_M`), never inside its footprint; a door's sill on the highest ground across the door as drawn
  (`meshes.door_ground` reads the drawn door; the building is redrawn on that floor; a door that would be lost stays
  low; shops keep the floor at their point). Nine regions: pavement > 0.1 m under its street 3,329 -> 1,381 m^2, kerb
  below the road 473 -> 228 m; doors 6,091 kept; sills buried > 5 cm 1,286 -> 0. Cost: doors standing over steep
  ground (#81). Review FAIL (the first door rule read the wrong bay), fixed; re-review PASS-WITH-UNVERIFIED.
- **#51 + #64 (D75, ada10cd):** `rail.shape_ground`. Hempstead Lane's rails flush (RAIL_FLUSH_M 8 mm; the low one
  stood +0.03..+0.05 m proud); the station's 10 m rise-and-fall over 0.05 m: 7 places -> 2 (E 547504's 0.24 m
  gone; E 547334 a deck's end as before); no ditch behind the platform (review FAIL of the first version, fixed);
  re-review PASS-WITH-UNVERIFIED. #64 stays open: E 547302 rises and falls 0.075 m (the centreline DTM's own dip).
- **#19 step (a) measured** (comment on #19): Rocks Road, Eastbourne Road S and Bird in Eye Hill run in sunken lanes
  (a 5-6.5 m floor between 2-4 m banks), drawn 2-4.6 m to one side of the floor with one edge up the bank.
- 3 Shepherds Way (coordinator's question): the D22 blend moves its outline near-rigidly (3 mm x 3 cm); the roof
  ledge and the wall line are the roof refit's (buildings).
- Scratch: `C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\t9\`
  (exp73c.py sweep, railglb.py, xsec19.py, proto3.py); `wip/town-73` keeps `wip-town-scripts/`.

## Next
1. **#64's rest (E 547302):** lower to the DTM's highest ground across the track, TrackLevel-smoothed, instead of
   the centreline (0.045 there on the captured DTM, reviewer); then close #64 and #51 on their Unreal pairs.
2. **#19 step (a):** snap a road's centreline onto the DTM's floor where it runs in a clear trough (at least 4 m
   wide, banks over 1 m) a few metres off (`xsec19.py` finds it); the three spots first, measured with
   `tools/street_ground.py`; likely fixes #75's zigzag kerbs at the same streets (re-measure #75 after).
3. #73's rest: the nursery-lane crease (547539/119639), path ramps (a path leaving a levelled street no steeper than
   the banks), the four test gaps. Then #68, #81 after the owner sees the doors.
4. Coordinator, low priority: vertex normals against their faces in roads (55), water (43), rail (1) (the unreal
   lane's `experiments\pending-scripts\flipped78.py`): check for #78's causes (a clip crossing just past an edge,
   zero-area triangles from fans/earcut over collinear points); open an issue if real.
5. The next region by D33's order (the fringes), `add-region`, CI seed first; then #42, #43, #60, #35 (partly by
   D75: the platform's east end +0.46 -> +0.33 m over the DSM), #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- #81: do doors standing over steep ground read right (after the Unreal check of 01a4fd5)?
