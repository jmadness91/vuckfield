# Lane: buildings

Last updated: 2026-12-09
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80), and the building parts of meshes (shared with care: build.py, meshes.py). Queue: `gh issue list --label
lane:buildings`.

## Now
- Session 10 handed off (context long), the owner keeping the lane going: next #92, #91, #41. #87 closed; #79
  (af1b8bc) and #81 (946da0e) on main, UNVERIFIED in Unreal (the check of #79 #81 #85 #87 and town's normals is
  running; it frames #92's two doors). Textures' walls batch 2 (#80 #83 #84 #88) still to land: re-measure #81 on it.

## Done this session (tenth buildings session, 2026-12-09)
- **#87 closed (CI red, p1):** the platforms' lon/lat projections put corners up to 3e-9 m apart; GEOS's
  minimum_rotated_rectangle made that 1.3e-5 m and the wings fit (cut lines rounded to 0.1 mm) chose another set for
  9 Harlands Mews. Frame.of reads extent and centre from the outline (61c49fd; lesson 3acc345). CI green.
- **#79 (af1b8bc, D79; three reviews):** ledges the LIDAR does not show run on as catslides, down to the base at most;
  `ledges` counts a side with 2+ open rays in LEDGE_M; D63 keeps D50's median (the new count turned The Highlands'
  front gables into hips). 20 roofs move, none worse; ledged roofs 127 -> 115. 3 Shepherds Way keeps a 0.72 m strip
  on its west gable's end (its run fits worse). Blender pairs `previews\b79\after\pairs\`.
- **#81 (946da0e, D80; two reviews):** front steps: 798 doors over their ground, 785 flights, 13 with no room (10 on
  party walls: #91), 24 short; per-line footway and hard limits; side faces by column (no needles); 1.3 m whatever the
  door quad. Pairs `previews\b81\after2\pairs\`. Follow-up #92 (landing blocks flush with paving).
- Reviews for textures: walls batch 2 PASS-with-notes, then batch 2 + #88 PASS-with-notes (grey stubs at a wall's
  foot, t88-towncentre-473886971). Owner's answers: #8 closed (The Highlands is the pub), Lion Mews' ridges kept, #47
  closed not planned. #78 closed on the Unreal PASS (3 Shepherds Way's line gone).

## Next
1. **#92 (p2):** steps read the terrain, paving is drawn up to 0.15 m over it (kerb-capped lower), so 14 of 194
   landing blocks lie within 1 cm of it. Coordinator's suggestion: seat the step on the higher of the terrain and the
   drawn paving, or keep a gap of at least ~2 cm. The drawn paving's height is `streets.surface_mesh`'s
   min(ground, `_kerb_cap`) + LIFT_PAVED_M on Streets.paved (#85: drawn, not paved_near): hand building_meshes a
   sampler. Measure (`b10\measure81.py`, the reviewer's `rv81\flush.py`), test, Blender, review, push.
2. **#91 (p3):** front_door on party walls (the 10 listed). 3. #41's four candidates; then #86, #59, #30, #74.
- When batch 2 lands: re-measure #81 on a capture of its build; the real-data step test can then read each sill from
  the door quad's foot.

Helpers in the scratchpad `b10\` (may be gone):
- `build_cap.py CAP all` (build all, keeping building_meshes' inputs), `measure81.py CODE CAP OUT regions` (every
  door and flight), `door_at.py`, `buildcopy.py`, `render81.py`, `render79.sh`, `mut81.sh`; captures `cap79f\`
  (af1b8bc's inputs), `cap81f\` (946da0e's).
- Fits: `fitall.sh TAG CODE`, `moved2.py A B TOL`, `one79.py CODE region/wid`, `defects_some.py`; `fit_c79c.json`
  (af1b8bc's roofs). #87: `probe87.py`, `repro87.py`. Reviews: `rv79b\`..`rv79d\`, `rv81\`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build c:\source\vuckfield-unreal\build` (main's).

## Blocked / waiting on user
- #81: the 5 flights capped at 8 risers down a bank end in a block (new-barn-lane 1355275717, town-centre 522971032's
  3.4 m): keep, or run on to the ground? (sent 2026-12-09)
