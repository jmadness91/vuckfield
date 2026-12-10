# Lane: town

Last updated: 2026-12-10
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- Region 11, Budletts (#32), is on main as **8abd794** (D32.1): defined, on its sunken lanes' floors, built by every
  lane; **not yet in the world** (world.json). UNVERIFIED in Unreal. Next: the join.
- Untracked in the worktree, for the join: `world-builder/cameras/32-budletts-join.json` (9 cameras, `cameras.py check`
  exit 0). Keep it out of any other commit.

## Done this session (16, 2026-12-10)
- #89 and #90 judged on their Unreal pairs (89-pavement-ends-2fedd7e, 90-driveway-paths-351174a): both read right;
  commented and closed. #90's "kink at the bottom" is the ground's own dip (0.40 m in 2 m to the door); steps as steps
  is #67.
- **8abd794, #32, D32.1:** `regions/budletts.json` (the #32 draft; coopers-view moved onto Coopers Green Road; the bypass
  is the A26). Its point classes were re-binned for the approved bbox (the cached ones were the draft's, to N 123864);
  the CI seed was published first (116.3 MB, 11 regions). The first build's crash became #123 (textures, fixed 062a687).
  - The A272 (Budletts Lane, 247 m) and Millwood Lane (143 m) go onto their floors, with no pavements (D78).
    `road_floors.py` merges two stretches of one road on one side within MAX_MISS_M (the A272 came as two overlapping
    lines) and flags overlaps left apart.
  - Measured (budletts without -> with the lines): A272 carriageway on its floor line 59 -> 100 %, max over it 1.17 ->
    0.34 m; carriageway over 15 deg 108.8 -> 92.1 m^2; paving -1,519 m^2.
  - Looks for the owner (in D32.1): banks cut back to a shelf beside the A272 (shaped for bands not drawn); the
    Willows Sawmill shed's lane door on a 7-step flight, with saw-tooth ground along that wall.
  - `test_floors.py`: the tool tested on a rotated road (16 of 16 mutants killed); the kept-line tests read every defined
    region and skip only at the end. Review rv32: FAIL, then PASS-WITH-NOTES, notes fixed. Full pytest 1384 passed.
  - Blender pairs `c:\source\vuckfield-town\previews\b32\after\pairs\` (5); viewpoints `previews\b32\views\`.
- Scripts, scratchpad `...\b08dbacc-...\scratchpad\town16\`: join_edits.py, vfcli.py (another checkout's CLI),
  crossing2.py, seamz.py, seamdtm.py, mfl.py, tmoved.py, glbdiff.py, prof.py, xsec.py, fsec.py, onfloor.py; builds b0
  (budletts without floor lines) and join\ (the join tried; its `data\cache` is a junction: `rmdir` it before deleting).

## Next
1. **The join (#32):** `python -I scratchpad\town16\join_edits.py c:\source\vuckfield-town` makes it: world.json
   (budletts, walk ringles-cross-to-five-ash-down, 4 viewpoints), ringles-cross's walk `to-budletts` and text, budletts'
   walks from the joined crossings (London Road 547424.46, Coopers Green Road 547745.10 at N 123000). Tried in
   `scratchpad\town16\join`: the world walk is 1,372.9 m, seam gap 0.0. **Open:** the terrain steps 0.010 m across the
   seam at 548276/123000, a track junction (682003871, path 790342673): test limit < 0.01. Both seam rows are the DTM
   before the join and shaped after; find which shaping step reads past the 64 m DTM margin, or what else each region
   sees differently there (lesson 2026-12-09, #19). Then push through `pushq.py` with the camera file; every region
   rebuilds (D77 lines are every region's input, ~15 min at --jobs 3). Ask for an Unreal check of the cameras after.
2. #101 (pavement wedge gaps at bends), then #97 (the Framfield Road terrace).

## Blocked / waiting on user
- Owner asks: #115 (Eastbourne Road S's pavement), #42 (bridge pavements), #116 (#88 step 2), #117 (conifers),
  #120 (the town pairs). The Budletts looks (A272 shelf, the shed) go to the owner with the join's Unreal pairs.
