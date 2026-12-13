# Lane: buildings

Last updated: 2026-12-13
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- #41 is on main as **44e9bc0** (D41.2 one-side trims, D41.3 towers inside the footprint), **UNVERIFIED**: its camera
  file `41-one-side-trims.json` (8 cameras) rides the next Unreal check (the coordinator's -Quick, ~16:30). Close #41
  after it pairs. D59.2 is VERIFIED (the -Full on 18ef948; #59 commented). Next: #148.

## Done this session (twentieth buildings session, 2026-12-13)
- **#41 pushed** (44e9bc0, one commit; gate: every region rebuilt on 621f7a8, 1816 passed, 7 skipped).
  - The Oast House (town-centre 462396005): given the kiln's box, the cost takes it (0.618 of the single roof, ACCEPT
    0.7); the search never offered it (`_sliver`: the kiln 1.6-2.0 m from both long walls). D41.3: after the ordinary
    choice, where 6+ samples stand TOWER_RISE_M (1.5 m) over the chosen roof's top, towers inside the footprint
    (`wings._tower_boxes`) are searched; a set replaces the choice only if it costs less, hides nothing and, refined,
    keeps a tower that high. All 11 regions: 11 of 6,659 offered, only The Oast House changes (v2, gated on the single
    roof's top: 124 offered, 14 changed, ledges up). The kiln: a hip, its top 10.8 m up (Blender pair trim-005).
  - The review's test gaps R1, R7, R8, R9, R19 (6 of 6 mutants killed); the re-review's notes: the gate's tests (spies
    on what is offered: a rough gable, a block above the single roof, an L; T10-T12, the rim mid-side T5/T6), a refined
    set without its tower refused; 7 of 7 killed. D41.2's numbers from the built glbs; cameras re-aimed (646, 035, 399).
  - Re-review PASS-WITH-NOTES: only the 8 trims change in the built glbs (5 neighbours' walls, Freeman Forman's yard
    paving +31.8 m^2, Monks Walk footway +6.0, 14 terrain triangles, 4 trees); Monks Walk's gable becomes flat (LIDAR
    flat at 5.5-6.4 m); Holy Cross untouched. #152 opened for the trim's 8 surviving mutants (p3).
- Lessons (lessons.md, Buildings): s19's five on #41, and: a trim turns features into slivers (fit the known shape
  first, D48); gate a new hypothesis on the choice that stands, with a margin; a direction test's candidates;
  synthetic features on the cut grid both ways; a gate no test reaches (spy on what it offers).

## Next
1. #148: `meshes.is_shop` misses 36 town-centre businesses tagged by amenity on the building way (Greggs, Domino's,
   Nationwide, The Grill at 188...): reuse `osm.SHOP_AMENITIES` (town's f923385, D147.1) on building ways. `frontages`
   follow `is_shop`, so the pavement fills move too: tell town on #148 before pushing. A visual change: cameras on
   the shopfronts gained, preview, review.
2. #153 (p3, from town's #97 d16f957): the town-centre house at 547896/120762 counts a storey more on 0.15 m of
   front ground (7 doors moved 0.14-0.18 m lower, one lost its step); a storey count must not flip on that little.
   Questions to town on #153.
3. #30; #152 (p3): fixtures for the trim's surviving mutants (S5 needs a decision first).

Helpers in the session's scratchpad `buildings-s20\` (may be gone): `tower_scan.py` (towers on/off per building, all
regions; `tower_scan.pkl` v3, `tower_scan_v1.pkl` v2), `scan_cmp.py`, `tower_plan.py`, `kiln41.py` / `kiln41b.py`
(explicit kiln boxes), `render41.py` (the camera file's cameras in Blender, `--build` and `--pair`), `mut_gaps41.py`,
`mut_gate41.py`; `bmain\` (main 9223d56's build, code cb6137df84e178c5, with `world\`). The reviewer's
`reviewer-buildings-41-s20\`: `rv_diff.py` (two builds compared glb by glb, triangle by triangle), `rv_rms.py`,
`mut_tower.py`. The worktree's `build/` is 44e9bc0's (on 621f7a8).

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\` and, for
`--world` (world-level camera strings), `<dir>\world\`.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render). #131: 437671717's door in the row of doors, not on
  the stagger (close if agreed). #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119:
  the buildings pairs; #99: outbuildings from the LIDAR.
