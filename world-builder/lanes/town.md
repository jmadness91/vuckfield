# Lane: town

Last updated: 2026-12-14 (session 27, handoff after #157's drives landed)
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement, hedges (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:town`.

## Now
- **#157 drives on main as 8fa15a1 (D157.2), UNVERIFIED** in Unreal: camera file `157-drives.json` (3 cameras, as
  given on the build). `M_drive` is new in nursery-lane's roads.glb (only the first slice has cars).
- **#158 hedges (da718b9, D158.2): QUICK-VERIFIED on f9847c4** (1deee90). Unreal asks (#158, 7690390161): merge
  hedges.glb's 820 meshes (one a hedge) into a few a region (e.g. one per 150 m cell): they took ~14 of the -Quick's
  27 import minutes. A look question too: from 30 m up the shrub polygons are flat-topped, straight-sided blocks.

## Done this session (27, 2026-12-14)
- **#157 drives, 8fa15a1 (D157.2):** `streets.drive_mesh`/`drive_lift` (on the ground's triangles, the edge at the
  pavement's drawn top read 2 cm inside it, 0.03 m a metre in, skirt, world-phase UVs), `textures.SPECS["drive"]`
  (town's stand-in, the footway's procedural asphalt; textures to pick), `hedges.build`'s third value (the cover,
  pieces as found + COVER_M), `cars.place(hedges=)` (buildings' file: one argument, one line), build.py (place,
  draw, place again on the drawn drive; `counts.drives_m2` only where drawn). nursery-lane: cars in a hedge 3 -> 0,
  drives 9 -> 8, drive cars 12 -> 8, kerb 3 -> 6, unplaced 2 -> 3; mouths flush (572/572 within 1.3 mm). Chose
  drives yield to hedges (measured both ways; seam-robust), not hedges to drives. Review rv157 PASS-WITH-NOTES, all
  fixed (an 8.4 cm lip at one mouth; car height; two mutants; drives_m2 in every manifest). 25/25 mutants killed.
  Gate: 11 of 11 in 18.1 min (--jobs 2, beside the -Quick's Unreal step), 2435 passed in 16 min. Took D157.2 (landed
  first; buildings' stance becomes D157.3, posted). Previews: `scratchpad\town-s27\render\c_after\pairs\*.jpg` (car
  boxes), `f_after\pairs\*.jpg`, `e2c\drive-from-the-lane.png`.
- The hedges' seam test skips a stale pair (unreal's ask on #158, answered).

## Next
1. **Hedges' meshes merged** (unreal's ask above): a few a region, by cell; every hedges.glb changes once.
2. **#158 the trees' context field**, on `ground.Ground.cover_at(e, n)`: street (within a few m of a carriageway or
   pavement, the plan), riverside (near `water.outline`), woods (cover wood / dense canopy), garden (town lawn);
   perhaps field (countryside, meadow): measure the shares per region first. **The importer unpacks trees.json's
   rows by position** (`x, y, z, h, r, _, yaw = row`, `vuckfield_ue/__init__.py` ~685): an 8th field breaks it. Put
   the context beside the rows (`"contexts": [names]`, `"context": [ints]`) or ask unreal on #158 to read by field.
3. From the -Full on 2b2437b: budletts' village hall flags end on a diagonal (they end along the post office's
   reach, SHOP_REACH_M mitred, parallel to its north wall, 9.5 degrees off square to the footway; plot
   `scratchpad\town-s27\hall_flags.png`, script `hallplot.py`): end the flags square to the kerb. A grass wedge at a
   side road's corner (`148-trade-shopfronts-e29ad25` view 05, town-centre). Then #167, #144, #150, #43, #134, #32.

## Blocked / waiting on user
- Owner asks: #132 (Budletts: A272 shelf, sawmill door, bbox), #115, #42, #116, #117, #120; hedges' look (#158).
- An Unreal check of `157-drives.json` (8fa15a1).
- wip branches: `wip/town-157-drives` deleted (merged); the 13 older `wip/town-*` wait on #118.
