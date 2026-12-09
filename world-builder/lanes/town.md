# Lane: town

Last updated: 2026-12-09
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5: 10 regions joined; `forge-rise` (region 10, the interior hole) on main as a0e3314, in the next Unreal check.
- **UNVERIFIED in Unreal:** forge-rise and its join (a0e3314: new-town, town-centre, new-barn-lane changed; three
  world walks), the normals check (1bcdce3: roads.glb in all regions, water.glb in 6, rail.glb in 2).
- Unreal PASS and judged on their pairs: #85 (D78, on 946da0e; closed), #51/#64 (D75), #19 step (a) (D77), #73 (D74).

## Done (session 11, 2026-12-09; stopped before its handoff, recorded by session 12)
- #85 (D78, 0ad1d59): no pavement along a kept floor line whose floor leaves no room (`floor_width_m`,
  `streets.no_room`; `Streets.paved` vs `paved_near`); 2,688 m^2 less paving. 74d88bb: #73 item 4's tests. Closed
  #51, #64, #73 (path ramps -> #90); #19 (a)'s spots read right; #75 re-measured; opened #89, #90.
- Normals check reviewed (PASS-WITH-UNVERIFIED; `previews\n78\after\pairs\`); forge-rise surveyed (comment on #32).

## Done this session (12, 2026-12-09)
- **Normals pushed, 1bcdce3** (rebased on 34a18cb, all nine built; harlands' buildings.glb byte-identical with main's
  code; pytest 875 passed). Faces with a normal over 90 deg off 104 -> 11, over 120 deg 16 -> 0.
- **forge-rise (#32), region 10**, E 546900-547200 x N 120150-120700, the world's interior hole:
  - CI seed first (source-data 102.3 MB, ten regions; the 2009 flight reaches 60 % of the crop: 14 of 87 roofs from
    the photo); definition 33104c9, join 3f14040, review fixes a0e3314; 87 buildings (5 over seams drawn at
    last), 87 doors; `tools/road_floors.py`: no floor line.
  - Join: world.json, three walks (forge-rise-to-high-street 423 m, pleasure-ground-to-new-town 364 m,
    shepherds-way-to-pleasure-ground 557 m; legs at 0.0 m), 8 viewpoints; new-town's apron 137 -> 0 cells,
    town-centre's 8 -> 0; roofs near the seams refit by the shift blend (town-centre's 38 moved outlines rms 0.250 ->
    0.239, none worse by 0.1 m). Review FAIL (two seam tests assumed something crosses every seam), fixed: the seam
    tests read the shared stretch only. Rebuilt on textures' batch 2 (15a8b0b): pytest 1002 passed, 3 skipped.
  - Blender pairs `previews\fr\after\pairs\` (7); the unreal lane's befores `experiments\before-forge-rise-946da0e\`.
- #85 judged on `pavements-85-946da0e\` and closed (Rocks Road W reads right; square ends are #89).
- #94 (buildings, D74's owner): agreed door_ground reads the drawn paving; proposed a doorstep-depth read for the 11
  doors facing a bank (else a retaining edge, a town issue).

## Next
1. After the next Unreal check: judge forge-rise on its pairs (the 7 cameras, the walks); close #32's region-10 step.
2. #75 (Eastbourne Road N's kerb swing; the Framfield Road terrace), #89 (pavement ends ramp down), #90.
3. The next fringe region, north of ringles-cross (Budletts, the A272; OSM looks incomplete: 145 LIDAR blobs
   unmapped; it brings back test_world's real-data apron test), then #68, #42, #43, #60, #35, #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Eastbourne Road S (548338-548484/119584-119476): is there a pavement? D78 dropped both sides (asked via the
  coordinator); if yes, a per-line override against D78.
- #88 step 2 (cut the ground back from uphill walls) waits on the owner's look at the blank uphill walls.
