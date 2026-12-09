# Lane: buildings

Last updated: 2026-12-09
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 11 handed off (context long). #92 (D83, 5886c88) and #91 (D84, 70b3fae): Unreal PASS on 57152eb (close #91
  when its pairs read right). #94 (D86) on main, UNVERIFIED (the next check; befores `before-94-5886c88\`). Next: #96.

## Done this session (eleventh buildings session, 2026-12-09)
- **#92 (D83):** steps planned on the ground as drawn (`steps.DrawnGround`: terrain + roads.glb's top faces); a
  flight ends where a near-level pavement meets it on 3 of 5 lines (`_met`). On batch 2: treads standing within 2 cm
  over level paving 6 -> 0. Unreal (946da0e befores): no flicker in stills; the fault was interpenetration.
- **#91 (D84):** 322 doors (not 10) were drawn against a building (front_door's ray runs through the next house).
  building_meshes reads the drawn door (`_walled`), front_door picks again (`skip`, `REPICK_AT`): 322 -> 1
  (`front_doors_walled`), 321 moved; 84 now face gardens (their street walls are shared).
- **#94 (D86):** door_ground reads the drawn ground at the door and over a doorstep (0.6 m) in front, the sill
  `CLEAR_M` over paving; a sill leaving no storey falls back to the terrain's (`doors_on_terrain`, 3). Buried sills
  430 -> 2; no door lost; 1,143 floors rise > 5 cm (max 0.58 m); flights 314 -> 712. 11 seam doorsteps reach the
  neighbour's paving, unread (known limit). Town's conditions are on #94.
- Opened #94 and #96 (p2: semi halves' ridges 8.7 cm apart, median). Closed #79, #81 (Unreal PASS on 946da0e).
- Review of textures' #95 (ridge caps): FAIL, sent 2026-12-09. A whole ridge's cap goes on the wrong side where
  `line_merge` (not directed) reverses a line (roofs.py:769); 3 ridges confirmed; fix `directed=True`. Reviewer's
  scripts: scratchpad `rv95\`.
- #91's and #94's glb tests skip a build made before them (the unreal lane's stale-build failures). Deleted
  `wip/buildings-79`, `-91`, `-92`.

## Next
1. **#96 (p2):** fit a semi's or terrace's halves (`roof_pairs`' groups) to one eave and ridge where their fits
   differ by under ~0.3 m (2,015 touching pairs: ridge median 8.7 cm apart, 8 % within 1 cm; 865 pairs 5-30 cm).
   `b11\semi.py`. Compare a whole-town roof metric (lesson D48); no pair worse by > 0.05 m rms.
2. Re-review #95's fix when textures asks (`rv95\bands.py`, `analyse2.py` rerun on their build). Close #91 on its pairs
   (57152eb's afters), #94 on the next check's.
3. Re-measure #81 on batch 2 (the real-data step test can read each sill from the door quad's foot); #41's four
   candidates; then #86, #59, #30, #74. Housekeeping: delete remote `wip/buildings-94` and the scratch worktree
   `b11\wt94` (`git worktree remove`) once #94 is on main.

Helpers in the scratchpad `b11\` (may be gone):
- `run92.py CODE CAP BUILD OUT regions` (building_meshes on captured inputs, drawn ground from a build's roads.glb,
  writes buildings.glb + flights.json), `cmp92.py A B` (door by door), `m92.py`, `flushcat2.py`, `cams92.py` and
  `cams91.py` (before-cameras), `m91.py`, `a91.py`, `m94.py` (sills by building), `paveover.py` (FLOOR_QUAD=1 for
  D81's door quads), `seam94.py`, `buriedcat.py`, `run94.sh`, `dbg94.py`, `semi.py`.
- Captures: `b11\cap91\` (main with #91's building_meshes inputs, 10 regions); `b10\cap81f\` (946da0e's).
- Scripts write files through `.py` files run with `-I`: heredocs turned `\b` into a control character twice.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield-unreal\build` (main's).

## Blocked / waiting on user
- #81: the 5 flights capped at 8 risers down a bank end in a block (new-barn-lane 1355275717, town-centre 522971032's
  3.4 m): keep, or run on to the ground? (sent 2026-12-09; unchanged by #92, #94)
