# Lane: town

Last updated: 2026-12-13
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- **#97 is on main as d16f957 + e9aa176 (D97.1), and the issue is closed. It is UNVERIFIED in Unreal.** Cameras:
  `97-framfield-terrace.json`, 4 views. Main is verified up to 9223d56.
- **#147 (f923385, D147.1) is UNVERIFIED too.** Cameras: `147-high-street-flags.json`.
- **The textures lane's #127 step 3** (wip/textures-127s3, da8ab01): I reviewed it on #127 and found nothing
  blocking. It holds the push turn now. I told them #97 also edits `plan`.

## Done this session (22, 2026-12-13)
- **#97 (D97.1), on main:**
  - A region's JSON keeps `no_pavement` stretches: `streets.kept_strips` and `plan(no_pavement=)`. Each region reads
    its neighbours' stretches within 60 m.
  - Hempstead keeps one: Framfield Road's north side, 32 m, E 547883-547913.
  - Paving more than 0.1 m under the ground there: hempstead 29.3 -> 0 m^2, town-centre 10.6 -> 0 m^2.
  - Side effects:
    - 7 doors stand 0.14-0.18 m lower: on the ground, no longer on the frontage fill;
    - one town-centre house counts a storey more;
    - 2 town-centre ground vertices are 0.45 m lower behind the west ramp;
    - town-centre's outlines move by up to 1.4 mm elsewhere (`plan`'s second `surfaced` pass).
  - Review rv97: PASS-WITH-NOTES, notes fixed or recorded.
  - Mutants: 20 of 20 killed.
  - The gate: `build changed` 8.5 min (all 11 regions); pytest 1,770 passed.
  - Blender pairs: `previews\97\after\pairs\`.
- **#127 step 3 reviewed** (comment on #127). The flags' guides are seam-safe:
  - all 11 bboxes lie on the 25 m grid;
  - every guide within 30 m of a seam is held by both regions.
- **Issues:** #153 opened for buildings (the storey count flips on 0.15 m of front ground).
- **Scripts:** in the scratchpad `...\e2f3177e-...\scratchpad\town-s22\`. The review's are in `scratchpad\rv97\`.
  - `under97.py`: buried paving, by cluster.
  - `left97.py`: what is left near a strip.
  - `climb97.py`: the DTM climb along a kerb.
  - `strip97.py`: a kerb line from a way's edge.
  - `glbdiff97.py`: two builds' glbs, by cluster.
  - `cmp97.py`: pieces away from a change.
  - `west97.py`: the ground vertices the shaping moves.
  - `mut97.py`: the mutation spec.
- **Branches:** `wip/town-97`, `wip/town-142`, `wip/town-127` and `wip/town-147` can go; all are on main. Deleting
  a remote branch was refused by the auto-mode classifier, so it is left to the owner.

## Next
1. **#143 and #145 together:** both are `_top`'s sliver guards; #145 suggests a constrained Delaunay triangulation.
   Each changes every surface's mesh, so each is its own push. Then **#144**, the Buxted Road deck end.
2. **#150:** rule 2 by cross-section. Tell textures on #127 first.
3. **#43** (town-centre's 7 m offset, six houses), **#134** (paths flush), then the next region (#32).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, the D32.2 bbox), #115 (Eastbourne Road S's
  pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
- An Unreal check of `97-framfield-terrace.json` and `147-high-street-flags.json`.
