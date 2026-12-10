# Lane: town

Last updated: 2026-12-10
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- Budletts (region 11, #32) is **in the world** as **f35d3fc** (D32.2), UNVERIFIED in Unreal: it needs a -Quick of
  `world-builder/cameras/32-budletts-join.json` (11 cameras). Main is verified up to b1741ff (-Full PASS).
- Next item: #101 (pavement wedges at bends), prototyped in scratch, not on any branch.

## Done this session (17, 2026-12-10)
- **f35d3fc, #32, D32.2: budletts joins the world.**
  - The world walk ringles-cross-to-five-ash-down is 1,372.9 m with seam gap 0.0; the seam's terrain step is 0.000 m.
  - Camera file `32-budletts-join.json`, UNVERIFIED. Blender pairs: `c:\source\vuckfield-town\previews\b32j\after\pairs\`.
    The two edge views (`b32-thimble-cottage`, `b32-east-edge`) are in `previews\b32j\after\`, unpaired.
  - **D32.2: the bbox moved to the surround's 25 m grid.** The approved E 548340 / N 123902 made the joined surround
    fail. The region is now E 548350 x N 123900, and two buildings stand over the world's edge on aprons (D41). Asked
    the owner on #132.
    - test_surround now checks every defined region.
  - **Skirt UVs.** The surround's skirt u is now east + north, because the old u reached 8,357 tiles against
    UV_MAX 8,192.
  - **Decks past a seam.** `bridges.find_decks(reach=streets.REACH_M)` now selects decks by footprint, and the
    manifest has a new key, `bridges_past_edge`.
    - Cause of the 0.010 m seam step: ringles-cross's track bridge 682003870 was a deck only to ringles-cross.
  - **Measured against main 05e2b87.** 9 regions are byte-identical; ringles-cross and budletts changed only at the
    seam and the new edges. The consequences are listed in the commit.
  - **Review and tests.** Review rv17 gave PASS-WITH-NOTES twice; the notes are fixed. Full pytest: 1,501 passed; the
    manifest fixture is refreshed.
    - Mutants: 14 of 14 killed (`mut_join2.py`, `mut_join3.py`).
- **Lessons (Town):** check a region against the world's rules when it is defined, not when it joins. Diff the captured
  inputs near a seam step. Build the review baseline from the base you will push onto.
- **#137 opened:** find_decks' candidate box is half a road's width short at a footprint's corner (p3).
- **Cleanup:** removed the scratch junctions (town16 join, rv32 repo/main, town17 main713/mainb17) and the stale
  scratch copies. Deleted wip/town-32-join.
- **Scripts** (scratchpad `...\b08dbacc-...\scratchpad\town17\`):
  - capshape.py: capture a region's shaping inputs and outputs.
  - nearest_diff.py, inputs_diff.py, seamrow.py: compare two captures.
  - samefiles.py, tmoved2.py, tmoved3.py (moved terrain by position), counts.py: compare two builds.
  - render_cams.py: a camera file through render_glb.
  - edgecut.py, edgestrip.py: bbox candidates.
  - The baseline build `mainb17\build` (main 05e2b87; its junction is removed).

## Next
1. **The -Quick of `32-budletts-join.json`** (the unreal lane, at the coordinator's call); then the Unreal pairs go
   to the owner with #132.
2. **#101.** Prototype: `town17\n101.md`, `p101_patch.py` + `p101_patch2.py` (apply to a pipeline copy), `m101.py`
   (measure on `build\street_ground\*.pkl`).
   - The rule: fill the wedge between two bands' end caps on the outside of a bend under 90 deg, at any node where two
     ways end, unless a third way's centreline runs through the wedge.
   - Measured: harlands +11.1 m^2, including Mallard Drive and Bullfinch Gardens; town-centre +14.7 m^2.
   - Still to do: unit tests with mutate.py, look at 547319/120944 and at the 2 band ends lost, a Blender pair.
   - Fold #137 into the same push.
3. **#97** (the Framfield Road terrace).

## Blocked / waiting on user
- Owner asks: #132 (Budletts: the A272 shelf, the sawmill shed's door, and the D32.2 bbox), #115 (Eastbourne Road
  S's pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers), #120 (the town pairs).
