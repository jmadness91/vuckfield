- **2026-12-15 (textures, #172 rv172): a test that skips without the photo set guards nothing where tests run.** My
  drive's photo test skips in CI, in mutate.py's copy and in any checkout before the fetch, so all 21 of my 21 kills
  came from the test that names the constants; with the set present, four photo-path mutants survived (not
  flattened, full occlusion, drawn at 1.25x, the footway's tile). The other FLAT kinds already had a
  synthetic-photograph test (`test_ground`, parametrized by name) that runs everywhere; adding "drive" to its list
  killed three. When a new member joins a family (a FLAT kind, a wall, a cover), grep the siblings' names in the
  tests first and join their parametrized tests before writing new ones.
- 2026-12-15 (textures, #172): a mean pulled in linear light is not the sRGB mean. `Kind.colour` pulls the linear
  mean; the drive's photograph read (147, 113, 93) as a plain sRGB mean and (150, 115, 96) in linear light, and the
  first test (sRGB, 1.5 levels) failed by 2.5. Compare means where the code pulls them.
- 2026-12-15 (textures, #172): a tint is quickest judged by swapping one image in a built glb. `retint.py` (copy the
  region's folder, pull T_drive's mean in linear light, append the new PNG to the glb's buffer) and a 3-view Blender
  render took about 30 s a variant, against 3 min a rebuild; two variants settled the drive's colour.
- 2026-12-15 (textures, rv159d): an archive copy for tests needs world-builder/, unreal/Scripts, unreal/Content/Python,
  unreal/Config and both .gitignore files, or a full pytest there fails 333 tests for want of them (mutate.py copies
  them; my mkcopy.py did not). My "26 passed" on the copy was a `-k` subset, which is fine, but say so.
- 2026-12-15 (textures, s19): the slips again: `sed -i` on a scratch script, two empty heredocs, `sed` on a comment's
  body, and a stacked waiter (a background until-loop on top of the build's own background job and its Monitor;
  stopped within a minute). All harmless; the Write and Edit tools and one waiter have no exceptions.
- 2026-12-15 (textures, s19): s18 measured a gate that reaches every region at ~35 min of turn (build 12, pytest 20);
  I took the turn at 15:07 for a 15:35 -Quick anyway. The build (the new set made all 11 stale by data) fit; the
  full pytest could not, and two reviewed items waited for session 20. Count the gate back from the check's launch
  before joining; if it does not fit, gate-build in the check's Unreal step instead.
