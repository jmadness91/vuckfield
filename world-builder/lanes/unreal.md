# Lane: unreal

Last updated: 2026-12-07
Folder `c:\source\vuckfield-unreal`, branch `lane/unreal`. Owns `unreal/`: the `vuckfield_ue` importer, materials,
lighting, the player, `Scripts/build_headless.ps1`. Runs the Unreal check for every lane: the only lane that
runs Unreal on this PC. Queue: `gh issue list --label lane:unreal`.

## Now
- Keep main verified in Unreal: after other lanes push, rebase, run `unreal\Scripts\build_headless.ps1 -Rebuild`
  (15-25 min), look at the screenshots, record the verdict in STATE.md's "Unreal check", send the owner
  before/after screenshots of anything that changed how the town looks.
- The owner opens the editor from this folder (`unreal\Vuckfield.uproject`) to see the latest verified world.

## Done this session
- (lane created 2026-12-07, D31; history before that is in git log and decisions D1-D30)

## Next
1. Unreal check whenever main has commits since the last run (STATE.md says which).
2. #29 soft dark smudges on walls near trees: hide-the-crowns pair in one level to find the cause.
3. #17 the void past the world's edge reads as sea from the air; #16 landmark red renders salmon.

## Blocked / waiting on user
- #13 the M1 exit test (Street View at three viewpoints) needs the owner's eye.
