#!/bin/sh
# Make a commit on origin/main holding only the lane file of <src> (the lane branch holds pipeline WIP that must not
# land with it). Prints the new commit's id.   sh lanecommit.sh <src> <msgfile>
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s16"
W=/c/source/vuckfield-textures
src=$1; msg=$2
F=world-builder/lanes/textures.md
cd "$W" || exit 1
git fetch -q origin || exit 1
blob=$(git rev-parse "$src:$F") || exit 1
export GIT_INDEX_FILE="$S/lane.index"
rm -f "$GIT_INDEX_FILE"
git read-tree origin/main || exit 1
git update-index --cacheinfo "100644,$blob,$F" || exit 1
tree=$(git write-tree) || exit 1
rm -f "$GIT_INDEX_FILE"
c=$(git commit-tree "$tree" -p origin/main -F "$msg") || exit 1
git diff --stat origin/main "$c" >&2 || exit 1
echo "$c"
