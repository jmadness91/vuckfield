#!/bin/sh
# Save session 27's scratch tools (and the #183 reviewer's) on a branch of their own, wip/buildings-s27-scripts,
# made from origin/main in the buildings worktree; then return the worktree to lane/buildings.
set -e
W=/c/source/vuckfield-buildings
S=/c/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/buildings-s27
R=/c/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/reviewer-buildings-183
cd "$W"
test -z "$(git status --porcelain)" || { echo "worktree not clean"; exit 3; }
git switch -q -c wip/buildings-s27-scripts origin/main
mkdir -p scratch/buildings-s27 scratch/reviewer-buildings-183
for f in glb_diff.py one_bld.py edge_split.py farval.py cent.py aim_roofs.py montage.py run_one.py run_real.sh \
         spec183.py mkcams.py rebuild4.sh why_new.py probe_reach.py probe_shift.py rr_diff.py lidar_grid.py crop.py \
         reach.py fit_at.py dirs.py near.py probe_bld.py savetools.sh brief_rv183.md c183_review.md; do
  [ -f "$S/$f" ] && cp "$S/$f" scratch/buildings-s27/
done
for f in census.py cmp_tree.py codehash.py explain.py fit_two.py fronts.py glbattr.py glbcmp.py mancmp.py mkmut.py \
         neighbours.py one_rv.py probe_row.py reads.py run_one_rv.py spec_rv183.py tercmp.py; do
  [ -f "$R/$f" ] && cp "$R/$f" scratch/reviewer-buildings-183/
done
git add scratch
git -c core.commentChar=';' commit -q -m "Buildings session 27 scratch tools (#183): D183.1's probes and measures, and the reviewer's (neighbours.py, glbcmp.py)" -m "Not for main. Scratch scripts kept so the next session can re-run #183's measures." -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q origin HEAD:wip/buildings-s27-scripts
git log --oneline -1
git switch -q lane/buildings
git status --short | head -3
echo "back on $(git branch --show-current)"
