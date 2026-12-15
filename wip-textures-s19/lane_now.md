## Now
- **#159 D159.2 and #172 D172.1: reviewed, gate-built, NOT pushed** (session 19 handed off for context before the
  full pytest, which could not run before the 15:35 -Quick). Branch `wip/textures-159-172-push` on origin: two
  commits on main 4250feb, a3f0bd5 (#159, D159.2 with its decisions entry and index line) and 5fd5768 (#172, D172.1,
  its decision, `sources.md` row and camera `172-drive-pavers.json`). Ready to push as they stand:
  - Both reviews passed with notes, all applied (rv159d: D159.2's wording; rv172: the drive in test_ground's synthetic
    photo test, its occlusion share in the photo test, cameras off the cars). Mutation: mut172 21 of 21; rv172's
    survivors R7, R10, R13 killed by the synthetic test, R9 by the occlusion assert.
  - The set `ambientcg-PavingStones118` is fetched into the shared cache (15:07), pinned in `photos.SETS`.
  - Gate build of all 11 in the worktree from 5fd5768 (15:08, GATEBUILD). If origin/main has not moved in
    `pipeline/`, `regions/` or `world.json`, `build changed --dry-run` shows it current: reuse it.
- To push (session 20): `git checkout -B push-159-172 origin/wip/textures-159-172-push`; `pushq.py join textures`,
  `wait`; if main moved, rebase (decisions.md, the index: union) and `build changed --jobs 3`; check.py; the full
  pytest (compare skips with 18); confirm nursery-lane's manifest `textures.drive == "ambientcg:PavingStones118"`
  and roads.glb's M_drive has `T_drive_N` and `T_drive_ORM`; `cameras.py check` on `172-drive-pavers.json`; `turn`
  at each step; push; `done`. D159.2 must land before unreal's D159.3 (check.py wants #159's decisions 1, 2, 3).
- #171 (e31c700): UNVERIFIED until a check carries it.
