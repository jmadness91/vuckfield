## Now
- #127 step 2 (D127.3) on main as 6520dd2, UNVERIFIED in Unreal (the pause's -Full shoots `127-paving.json`, 6 views):
  footway asphalt (ambientCG Asphalt031, worn), 450 mm flags (concrete_pavement_02 at 2.7 m), unsealed path
  (gravel_ground_01) by town's pieces; precast kerbs drawn (`_kerb`) on footways and flags both sides, earth under
  paths; every street skirt's UVs along its rim (`kerb_uv` in town's `_skirt`; a closed rim starts at its gentlest
  turn); footbridge decks footway; `glb.wrap` clamps each ONE_TILE axis (kerb v, ridge caps v, platform edges). The
  three sets are in data/cache/textures. In Unreal, look at the kerb's top line (does Interchange's clamp hold?).
- #106 QUICK-VERIFIED on 73a3168 (pairs `106-courses-73a3168`).

## Done this session (10)
- #127 step 2: built on town's paved_by, previewed (Blender pairs `textures-s10\r127\after\pairs\`), reviewed twice
  (PASS-WITH-NOTES; 44 of 44 mutants killed), town's review PASS; gate on aab1252: 11 regions in 8.9 min, tops by
  material = town's pieces, no skirt triangle of 1,291,810 off its UVs by over 1 mm; roads.glb +33.8 %, buildings.glb
  +4.9 %. Scripts on `wip/textures-s10-scripts` (`wip-textures-s10/`): pv127b.py (a preview build from a `git
  archive`), m127.py / sum127.py (tops and skirts by material), uv127.py (skirt UVs on built glbs), spot127.py,
  cams127.py + r127.sh (renders), fetch_to.py, patches and mutation specs. #106: verification commented.

## Next
1. #127 step 3: lay the flags along the kerb (`paving` pieces' UVs by the street's direction; town's pieces, my UVs
   in `paved_meshes`' tops). It also takes the flags' phase at seams (D127.3, Known). Ask town about the interface
   first, on #127.
2. #127 step 4: the markings (town's triangles on roads.glb; the `marking` material is in textures.py).
3. #100, then #93. Owner answers on #114, #112, #113.
- Consider keying `textures.CODE_KEY` on the AST, as `inputs.py` does (#135: a comment edit remakes every map).
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.
  A preview build runs from a `git archive` copy (pv127b.py), never the worktree; `cmd /c rmdir` its cache junction.
- Known since #127 step 2 (D127.3): the 3 m path and 2.7 m flags out of phase at most seams; a kerb's u restarts at a
  region's edge; a step's risers take the flags with v in metres above the datum; a footbridge deck is asphalt
  whatever its way's surface.
