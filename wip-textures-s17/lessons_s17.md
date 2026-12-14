- 2026-12-14 (textures, s17): pytest in an archive copy builds every region it finds unbuilt, at session start
  (conftest, VUCKFIELD_TEST_BUILD defaults to 1). One `-k nursery` run on a copy with 2 of 11 regions built started
  budletts beside my west-park build, 1 min before a -Quick's pipeline step; stopped at 2.5 min. In a copy, always set
  VUCKFIELD_TEST_BUILD=0 (the copy's own fresh builds still count as current).
- 2026-12-14 (textures, s17): I slipped on the rules again: one `sed -i` on a test file (a one-word swap) and one
  `python -c` with a path. Both worked; the rule has no exceptions. And twice I started a foreground `until` loop on a
  job that already had a background task to notify me: the harness moved it to the background, so two waiters ran.
  A job started with run_in_background needs no waiter at all.
- 2026-12-14 (textures, #159): a rule about what a per-vertex value reads over a triangle can still be a test of
  each point alone. "Zero every corner of each triangle that touches X" is "zero a vertex when X touches the six
  triangles round it" (a hexagon on the grid), so both regions at a seam make it alike, where a test over each
  region's own faces would not (a seam vertex sees only one side's triangles). Write the per-face rule as a
  per-vertex neighbourhood before coding it.
