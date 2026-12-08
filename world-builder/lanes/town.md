# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 9 regions joined; `new-barn-lane` (#32's strip) pushed as cab9b80 + bfc138a.
- **UNVERIFIED in Unreal:** the new-barn-lane join (new-barn-lane, nursery-lane, ridgewood, new-town). Main is
  verified up to ba08aa9 (#19 D66: PASS, pairs `roads-19-b95fe0b\`).
- **build/ is stale:** a stopped build left WIP-#73 outputs for harlands, hempstead, new-barn-lane, new-town,
  nursery-lane and ridgewood. Run `python -m vuckfield build all` before trusting real-data tests.

## Done this session (eighth town session, 2026-12-08)
- **#32: region 9 `new-barn-lane`**, E 547000-547400 x N 119500-120150. CI seed first (99.0 MB, nine regions),
  then the definition (50dda9d), then the join (cab9b80) and review fixes (bfc138a).
  - 138 buildings, 30 Red Clover Road at last; 53 road ways, 634 trees. Landmarks New Barn Lane and Wheatsheaf
    Avenue (roads: no building in the strip has a name).
  - Seams at |dz| = 0.000 on all 628 shared vertices (E 547400: 326, N 119500: 201, N 120150: 101).
  - World walks highlands-to-farm-drive 760 m, hereford-way-to-pasture-place 816 m, shepherds-way-to-new-barn-lane
    239 m, legs at 0.0 m. Six seam viewpoints added to world.json.
  - Neighbours: aprons on these seams gone, doors and trees unchanged; the D22 blend moves outlines up to 0.29 m;
    3 roofs gain a D50 ledge (new-town w424502950, w445243000; nursery-lane w430027303).
  - Review: PASS-WITH-UNVERIFIED (condition: rebase on f13abb8 and rebuild all nine; done, 684 tests pass).
- **#19 / #73 judged** on the unreal lane's pairs `roads-19-b95fe0b\`; comments on both. Zigzag kerbs are not step
  (a): logged as **#75**.
- **#73 started** on the owner's call (raise the ground against a house front): `wip/town-73` (67a7945, NOT on main).
  - `streets.under`: only vertices inside a footprint are spared (water and decks as before);
    `meshes.door_ground`: a door's floor at the highest ground across its own span.
  - Measured on nine regions (`wip-town-scripts/exp73.py`): kerb below road 473 -> 163 m; carriageway over 15 deg
    1,346 -> 1,202 m^2; nothing raised in a footprint or by water/decks; buried sills (>5 cm, door span) -> 0.
  - Not done: new-town w454072647 loses its door (ground +0.95 m against its wall).

## Next
1. **#73**: on `wip/town-73`, cap how far the ground may rise against a wall (in `levelled` and `banked`), so no
   door is lost and steps stay small; re-run exp73 on all nine (captures: `wip-town-scripts/hcap.py`); record D71
   (check the highest D on main first); reviewer; push; ask the unreal lane for harlands 547890/120506 (before
   cameras in `roads-19-b95fe0b\` 18-20), new-town 547778/120435, ridgewood 547292/119447.
2. **#64** (owner: level the ground under the station track): prototype `wip-town-scripts/p64.py` lowers grid
   vertices under the platform and between it and the track to the DTM centreline's median: the 0.51 m swing ->
   0.15 m (the rest is gradient). Fix before use: next to the decks (w403865117, w798097484) the median takes the
   river bed and lowered vertices up to 1.25 m; take G from off-deck samples, spare the deck ends, check the deck
   heights, the platform over the rail head, D56's rail measures.
3. **#51** (owner: raise Hempstead Lane to the rails): measured (`xing.py`, `x51a.py`): L rail 3.3-4.4 cm proud,
   R 1.0 cm; the lane falls 7-19 cm across the track, and crossing corners span 30.30-30.86 m. Raise only a strip
   about +-1.2 m of the centre to the higher rail's road level, ramp outside it; measure the bed beside the crossing.
4. Then: #19 step (a) (DTM cross-sections at Rocks Road, Eastbourne Road S, Bird in Eye Hill first), #75, #68,
   #42, #43, #60, #35, #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Does new-barn-lane read as Uckfield (after its Unreal check)?
