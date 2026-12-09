#!/bin/sh
# Capture building_meshes inputs for every region from the textures worktree's pipeline (never writes build/).
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/1965774a-332c-4802-989b-d025841a437e/scratchpad/s4"
PY=/c/source/vuckfield-textures/pipeline/.venv/Scripts/python
export VUCKFIELD_PHOTOS=0
export VUCKFIELD_BLENDER='C:\nonexistent\blender.exe'
cd /c/source/vuckfield-textures/pipeline || exit 1
for r in "$@"; do
  start=$(date +%s)
  "$PY" -I "$S/wip/capture.py" "$r" "$S/cap" > "$S/cap/$r.log" 2>&1
  echo "$r exit $? $(( $(date +%s) - start ))s"
done
