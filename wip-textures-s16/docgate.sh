#!/bin/sh
# Docs-only gate for a lane-file commit made on origin/main by plumbing (the worktree holds pipeline WIP):
# archive <commit> into textures-s16/dg, run check.py and the quick tier there with its own vuckfield.
#   sh docgate.sh <commit>
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s16"
W=/c/source/vuckfield-textures
DG="$S/dg"
commit=$1
[ -n "$commit" ] || { echo "usage: docgate.sh <commit>"; exit 1; }
if [ -e "$DG" ]; then
  [ -e "$DG/data" ] && { echo "dg/data exists: stop"; exit 1; }
  rm -rf "$DG" || exit 1
fi
mkdir -p "$DG" || exit 1
git -C "$W" archive "$commit" | tar -x -C "$DG" || exit 1
cd "$DG" || exit 1
"$W/pipeline/.venv/Scripts/python" -I world-builder/check.py || exit 1
cd "$DG/pipeline" || exit 1
PYTHONPATH="$DG/pipeline" "$W/pipeline/.venv/Scripts/python" "$S/whichvf.py" "$DG/pipeline" || exit 1
PYTHONPATH="$DG/pipeline" VUCKFIELD_TEST_BUILD=0 VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' \
  "$W/pipeline/.venv/Scripts/python" -m pytest -q -p no:cacheprovider tests/test_pipeline.py tests/test_inputs.py \
  --deselect tests/test_pipeline.py::test_textures_tile_seamlessly || exit 1
echo "docgate done"
