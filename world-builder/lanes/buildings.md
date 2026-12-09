# Lane: buildings

Last updated: 2026-12-09
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 11. #92 (D83) and #91 (D84) pushed, UNVERIFIED in Unreal. #79 and #81 closed (Unreal PASS on 946da0e).
  Next: #94 (batch 2 has landed; town's conditions are on the issue).

## Done this session (eleventh buildings session, 2026-12-09)
- **#92 (D83):** steps planned on the ground as drawn (`steps.DrawnGround`: the terrain and roads.glb's own top
  faces); a flight ends where a near-level pavement meets it on 3 of 5 lines (`_met`); risers under 0.05 m are no
  step. Treads standing within 2 cm over level paving 13 -> 0, within 1 cm of it 17 -> 0; flights 785 -> 729 (54
  landing blocks on paving gone, 26 landings cut back to a pavement). Unreal (befores on 946da0e): no flicker in
  stills; the fault was interpenetration (paving through flights), gone in the Blender pairs `previews\b92\after\pairs\`.
- Found and opened **#94 (p2):** drawn paving over door sills: 405 doors by more than 5 cm at the door (D74's
  door_ground reads the terrain), 11 by more than 0.3 m within 0.6 m. Town agreed a fix with conditions (the
  issue's comment): door_ground reads the drawn ground at the door and over a doorstep in front; after batch 2.
- Closed #79, #81 (owner's question on the 5 capped flights stays in STATE).
- **#91 (D84):** 322 doors (not the 10 filed) were drawn with a building within 0.2 m in front: front_door's ray
  from a wall's middle runs through the next house. building_meshes reads the drawn door (`_walled`) and front_door
  picks again past that wall (`skip`, three readings along each wall, `REPICK_AT`): 322 -> 1 (no free wall,
  `front_doors_walled`), 321 moved, front doors unchanged; 84 moved doors face gardens (their street walls shared).

## Next
1. **#94 (p2):** drawn paving over door sills. On batch 2's floors (D81 follows the door down): 424 doors by more
   than 5 cm at the door, 291 by more than 15 cm; 16 more than 0.3 m within 0.6 m. Town's conditions (issue comment):
   door_ground reads the drawn ground (`steps.DrawnGround`) at the door and over a doorstep (0.6 m) in front; floors
   only, within D74's limit; measure doors lost, sills under paving, D80's counts, raises, seam doors; new D citing
   D74. `b11\paveover.py` (FLOOR_QUAD=1 for batch 2's door quads).
2. Re-measure #81 on batch 2: the real-data step test can read each sill from the door quad's foot (D81 draws it
   from the floor). 3. #41's four candidates; then #86, #59, #30, #74. 4. Review textures' roofs batch 3 (#95, ridge
   caps) when asked. Housekeeping: delete remote `wip/buildings-92` and `wip/buildings-91` once on main.

Helpers in the scratchpad `b11\` (may be gone):
- `run92.py CODE CAP BUILD OUT regions` (building_meshes on captured inputs, drawn ground from a build's roads.glb,
  writes buildings.glb + flights.json), `cmp92.py A B` (door by door), `m92.py` (flights against drawn ground),
  `flushcat2.py` (test_steps' measures on dirs), `look92.py`, `cams92.py` (before-cameras), `m91.py` (walled doors on
  built glbs), `a91.py` (where moved doors face), `paveover.py` (#94's count). Captures: `b10\cap81f\` (946da0e's
  inputs); `b11\roads946\` (946da0e's roads/terrain glbs).

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield-unreal\build` (main's).

## Blocked / waiting on user
- #81: the 5 flights capped at 8 risers down a bank end in a block (new-barn-lane 1355275717, town-centre 522971032's
  3.4 m): keep, or run on to the ground? (sent 2026-12-09; unchanged by #92)
