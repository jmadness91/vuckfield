#!/bin/sh
# Run pytest args in the preview copy (textures-s16/pv), its own build, building off.   sh pvtest.sh <pytest args>
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s16"
cd "$S/pv/pipeline" || exit 1
PYTHONPATH="$S/pv/pipeline" VUCKFIELD_TEST_BUILD=0 VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' \
  /c/source/vuckfield-textures/pipeline/.venv/Scripts/python -m pytest -q -p no:cacheprovider "$@"
