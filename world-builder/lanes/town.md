# Lane: town

Last updated: 2026-12-09
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5: 10 regions joined. #75's deeper cut (D85, 956e764) and the bounds fix (57152eb) are on main.
- #89 is in progress on the pushed branch `wip/town-89`.
- **UNVERIFIED in Unreal:** 956e764 (D85: terrain.glb and roads.glb in all 10 regions). 57152eb is the bounds re-check,
  which carries forge-rise's placement FAIL; forge-rise itself passed every walk and view on 5886c88.

## Done this session (13, 2026-12-09)
- **Bounds fix, 57152eb:** `build._bounds_local` reads only the vertices a triangle uses. Unreal's FAIL on 5886c88 was
  landmark_forge-close, 234.5 cm off. New test over every built glb. Stray vertices: #98 (p3).
- **#75, D85, 956e764:** levelling cuts open ground by up to 2.5 m; 1 m within 5.7 m of buildings, water and decks
  and next to no-room lanes, tapering over 4 m (`streets._cut_limit`). Ten regions, main -> D85:
  - kerb swinging over 5 cm: 2,283 -> 1,684 m (628 m fixed, 28 m new); carriageway over 15 deg: 900 -> 689 m^2;
  - hidden paving: 211 -> 129 m^2; terrain newly over 45 deg: 164 -> 238 m^2;
  - buildings, water and rail glbs byte-identical; doors and steps as main.
  - Reviewer: PASS-WITH-NOTES, notes fixed. Blender pairs: `previews\c75\after\pairs\`, at the unreal lane's
    `before-75-5886c88` cameras.
  - #75 stays open: Eastbourne N's worst swing went 0.24 -> 0.13 m.
  - Tool: `tools/street_ground.py` now measures kerb swing, and its capture keeps the plan's inputs.
- **Issues opened:**
  - #97: the Framfield Road terrace needs a retaining edge, or no pavement there. Frontage gaps are kept paved:
    "paved only where level" dropped 1,098 m^2 of town-centre.
  - #99 (buildings): outbuildings from the LIDAR's building class.
- **forge-rise judged on `forge-rise-join-5886c88\`:** reads right.
  - 04's slab is Forge Close's band ending at a drive mouth and a dead end (#89's family).
  - 07's tiled-grass line at the edge isn't new; it is texture-side, passed to textures.
  - Close #32's region-10 step when the bounds re-check passes.
- **Budletts survey** (cartographer, scratchpad `bud\`; data now in `data\cache\budletts\`):
  - OSM's houses are well mapped. 111 unmapped building-class blobs, mostly outbuildings: about 80, median 38 m^2.
  - No 2009 aerial covers the box.
  - The draft north edge N 123800 cuts 3 buildings.
  - Two new estates are in neither OSM nor the LIDAR: Coopers View and The Bluebells.
  - The coordinator approved the region, after #89 and #90.

## Next
1. **#89:** finish `wip/town-89` (c576759), then measure it in all 10 regions.
   - What it does: `streets.band_caps` and `band_ends` find the bands that end with nothing past them (no-room strip
     ends, dead ends; not bends, junction mouths or decks), and `_ramped` lowers the paving's lift to the road's over
     RAMP_M (1.5 m).
   - Measured so far, on the captured inputs: about 610 ends; ramped, the top meets the road within 2 cm at all but
     about 90.
   - Look at ridgewood's worst (1.67 m off its road) before building.
   - Then build, compare doors and steps with main's build (#92 plans steps on the drawn paving), take Blender pairs,
     and push.
2. **#90:** the path ramp at 548109/119788, as a longer, gentler ramp up to a raised street.
3. **Budletts:**
   - Settle the north edge per D40: no line between N 123650 and 123860 clears every building, so look further north.
   - Record Coopers View and The Bluebells as known gaps in the definition.
   - Then the CI seed (fetching, binning and an empty aerial crop are already in the cache), the definition, the build,
     road_floors, the review, the join and the world walks.
   - It restores test_world's apron test.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Eastbourne Road S (548338-548484/119584-119476): is there a pavement? D78 dropped both sides; if yes, a per-line
  override against D78.
- #88 step 2 (cut the ground back from uphill walls) waits on the owner's look at the blank uphill walls.
- #99 (outbuildings from the LIDAR) is a direction choice for the owner.
