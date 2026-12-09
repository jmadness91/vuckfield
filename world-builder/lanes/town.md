# Lane: town

Last updated: 2026-12-09
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- Session 12: region 10 `forge-rise` (#32), the world's interior hole, per `add-region`.
- **UNVERIFIED in Unreal:** #85 (D78, 0ad1d59: roads.glb of west-park, harlands, hempstead, ridgewood; in the check of
  946da0e) and the normals check (1bcdce3: roads.glb in all 9, water.glb in 6, rail.glb in 2; the next check).
- Unreal PASS and judged on their pairs: #51/#64 (D75, on 3069c77), #19 step (a) (D77, on d01a57c), #73 (D74).

## Done (session 11, 2026-12-09; stopped before its handoff, recorded by session 12)
- **#85 (D78, 0ad1d59):** no pavement drawn along a kept floor line whose floor leaves no room for one. `road_floors`
  keep `floor_width_m`; `streets.no_room` marks the strip; its bands leave `Streets.paved` (drawn) but stay in
  `paved_near` (the ground is shaped as before). 2,688 m^2 less paving, roads.glb of west-park, harlands, hempstead,
  ridgewood; terrain.glb byte-identical. Review PASS-WITH-UNVERIFIED; Blender pairs `previews\b85\after\pairs\`.
- 74d88bb: #73 item 4's unit tests. Closed #51, #64 (on `crossing-station-51-64-3069c77\`), #73 (path ramps -> #90).
  #19 step (a)'s three spots read right (comment; #19 stays open for the town-wide offset). #75 re-measured on the
  moved roads, the Framfield Road terrace added. Opened #89 (pavement ends ramp down), #90. #88 went to textures.
- Normals check prepared and reviewed (PASS-WITH-UNVERIFIED; Blender pairs `previews\n78\after\pairs\`); pushed below.
- forge-rise surveyed and drafted (comment on #32: walks, seams, risks); the draft was on `wip/town-forge-rise`.

## Done this session (12, 2026-12-09)
- **Normals check pushed, 1bcdce3:** water vertex normals straight up; road skirt vertices split where the rim
  turns over 60 deg; rail parts area-weighted (`meshes.area_weighted_normals`, shared with buildings). Faces with a
  normal over 90 deg off 104 -> 11, over 120 deg 16 -> 0.
  Built on 34a18cb: harlands' buildings.glb byte-identical with main's code; only roads.glb, water.glb differ.
- Session 11's work recorded here and in STATE's town owner asks.

## Next
1. forge-rise (#32): CI seed (data, point classes, aerial crop fetched), definition, build, `tools/road_floors.py`,
   reviewer, join (world.json, three neighbour legs, `build all`, seam tests); 4-6 views and the world walk to the
   coordinator before the join's Unreal check.
2. #75 (Eastbourne Road N's kerb swing; the Framfield Road terrace), #89, #90.
3. The next fringe region, north of ringles-cross (Budletts, the A272; OSM looks incomplete: 145 LIDAR blobs
   unmapped), then #68, #42, #43, #60, #35, #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Eastbourne Road S (548338-548484/119584-119476): is there a pavement? #85 dropped both sides (asked via the
  coordinator).
- #88 step 2 (cut the ground back from uphill walls) waits on the owner's look at the blank uphill walls.
