# Lane: town

Last updated: 2026-12-13
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#147 is on main as f923385 (D147.1), and the issue is closed.** It is UNVERIFIED in Unreal: cameras `147-high-street-flags.json`, 5 views. The
  High Street's pavements carry flags on past 188-196 and Greggs; The Highlands' corner and Framfield Road (Kams Fish
  Bar, #150's lengthwise strip) change too.
- #142 (D142.1) and textures' #127 step 2 were verified by the -Full on 18ef948.
- **The textures lane's #127 step 3** (flags laid along the kerb, `wip/textures-127s3`) comes to me for review. It
  adds `Streets.guides` in `plan`. Answered a-c on #127 (2026-12-13 13:5x): guides in their push; every drawn way a
  guide; #147 changes the `paving` piece, so they capture again on it.

## Done this session (21, 2026-12-13)
- **Goal 1, the High Street in the -Full's 142-strips pair 02:** the whole pavement before 188-196 had turned to
  asphalt.
  - Not D142.1: it moved 0.42 m^2 there.
  - Not #127's materials: they drew what the pieces were.
  - **The cause was D127.2's shop rule.** 36 town-centre businesses carry their amenity on the building way (Greggs,
    Domino's, The Grill), which `is_shop` does not read. And the untagged rows between two shops (190, 194-196) lie
    more than 8 m from any.
- **#147 (D147.1), on main:**
  - trades tagged on a building way count as shops for the flags;
  - a sealed stretch under 35 m (half its outline) between two shops' flags is flags;
  - a stretch at the region's edge stays sealed (D22);
  - result: +1,797 m^2 of flags, only roads.glb changes, seams match;
  - review rv147: PASS-WITH-NOTES, notes fixed;
  - mutants: 20 of 20 killed;
  - Blender preview: `previews\147\after\pairs\`.
- **Issues opened:**
  - #147;
  - #148 (buildings: `is_shop` misses amenities on the building way, so no shopfronts on those 36);
  - #150 (p3: rule 2 splits a pavement lengthwise where a shop's reach runs along it, 51 runs and 695 m on main).
- Scripts are in the scratchpad `...\e2f3177e-...\scratchpad\town-s21\`:
  - `spot142.py`, `mshops.py`, `plotshops.py`: the pieces round a spot with the buildings' tags;
  - `proto147.py`: the gap rule's prototype, listing every gap;
  - `cap147.py`: plan on every street_ground capture;
  - `diff147.py`: clusters of changed pieces;
  - `plotpc.py`;
  - `variant.py`: one line of streets.py changed, then run on the captures;
  - `cmp147.py`: rv_cmp with every paving material.
  - The review's own scripts are in `scratchpad\rv147\`.
- `wip/town-142`, `wip/town-127` and `wip/town-147` can go: all three are on main and verified or reviewed.

## Next
1. **#97, the Framfield Road terrace** (hempstead 547903/120761): a retaining edge, or no pavement where the ground
   beside it climbs over 1 m.
2. **The textures lane's #127 step 3 review** when they send the range: `Streets.guides`, the seam phase.
3. **#143 and #145 together:** both are `_top`'s sliver guards; #145 suggests a constrained Delaunay triangulation.
   Each changes every surface's mesh, so each is its own push. Then **#144**, the Buxted Road deck end.
4. **#150** (rule 2 by cross-section; tell textures on #127 first), **#43** (town-centre's 7 m offset, six houses),
   **#134** (paths flush), then the next region (#32).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
