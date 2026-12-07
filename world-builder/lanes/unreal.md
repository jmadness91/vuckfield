# Lane: unreal

Last updated: 2026-12-07
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`, `Scripts/experiment.ps1`, `Scripts/compare_shots.py`; and
`pipeline/vuckfield/surround.py` (#17). Runs the Unreal check for every lane: the only lane that runs Unreal on this
PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Keep main verified in Unreal: after other lanes push, rebase, run `unreal\Scripts\build_headless.ps1 -Rebuild`
  (about 50 minutes with 5 regions), look at the screenshots, record the verdict in STATE.md's "Unreal check", send
  the owner before/after pairs of anything that changed how the town looks (`compare_shots.py`). Wait for a run with
  the editor's exit, not for `automation.json` (the previous run's file is there until the editor starts).
- The owner opens the editor from this folder (`unreal\Vuckfield.uproject`) to see the latest verified world.

## Done this session
- Unreal checks, all AUTOMATION PASS: 0434a77 (second run in the fresh folder), 253f1a9 (harlands), 44cd7b0 (#29,
  surround v1), 0958504 (railway, photo roofs, #31, #34, west-park, surround v2), 5db6a4a (west-park water),
  27273e0 (#20 aprons, 72ebe0a), c309a4b (#28/#37, ringles-cross alone, surround v3) - details in STATE.md.
- Surround v3 (c309a4b) after a second review (PASS-WITH-UNVERIFIED): under the aprons by the least it must (max
  1.20 m, was 5.87 m), holes in the regions' union get an edge and skirt, extent check.
- Automation (253f1a9): `_walk_level` waits for Play to end after an early return; reports record the game mode's
  pawn class. #33 opened (a fresh folder's first run spawns a DefaultPawn).
- `experiment.ps1` + `vuckfield_ue/experiment.py` (c9b9f5e): variants of a view in one built level (hide / noshadow
  / nodf by mesh path, console variables; refuses a variable that does not read back), and custom cameras;
  `compare_shots.py`: luma in fixed boxes, labelled pairs.
- #29 closed (44cd7b0, D36): region files wider than 100 m out of distance-field lighting (126-voxel cap = 5 m
  voxels); verifier requires it. New Town gable 18 -> 95, Nursery Lane gable 12 -> 60, sunlit walls unchanged.
- #17 closed (0958504 + 27273e0, D37): `python -m vuckfield surround`, coarse EA DTM rings (25 / 100 / 400 m to
  1 / 5 / 15 km) with holes and skirts, under the #20 aprons; reviewer FAIL on v1 (fixed drops poked through by up
  to 3 m / 20 m) fixed and tested on the real cached DTMs. #38 opened for the last 0.65 deg of void at the horizon.
- Railway checklist commented on #10 (platform's west end reads as a glitch); #40 opened (town: Rocks Road pavement
  sawtooth). Owner's screenshot set: `unreal\Saved\Vuckfield\pairs\owner-2026-12-07\` (10 jpgs).

## Next
1. Unreal check whenever main has commits since the last run (STATE.md says which).
2. #38 the horizon sliver (a farther, coarser ring short of the coast, or the sky atmosphere's ground colour);
   #16 landmark red renders salmon; #33 fresh-folder DefaultPawn.
3. D36 left open which consumer of the distance fields made #29's smudges (Lumen or DFAO): one experiment
   (`cvar:r.DynamicGlobalIlluminationMethod=0`, `cvar:r.DistanceFieldAO=0`).

## Blocked / waiting on user
- #13 the M1 exit test (Street View at three viewpoints) needs the owner's eye.
- How #29's and #17's results LOOK is unverified until the owner has seen the pairs or walked the world.
