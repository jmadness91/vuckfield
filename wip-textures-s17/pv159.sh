#!/bin/sh
# #159 preview build: a git archive of <commit> in textures-s17/pv, the shared data cache junctioned in, every region's
# alignment.json and the texture maps copied from the worktree's build, then `build changed --jobs <j>` or
# `build <region>...` there.
#   sh pv159.sh <commit> <jobs> [region...]     (no region: build changed)
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s17"
W=/c/source/vuckfield-textures
PV="$S/pv"
commit=$1; jobs=$2; shift; shift
if [ -e "$PV/data/cache" ]; then MSYS_NO_PATHCONV=1 cmd /c rmdir "$(cygpath -w "$PV/data/cache")" || exit 1; fi
if [ -d "$PV" ]; then
  [ -z "$(ls -A "$PV/data" 2>/dev/null)" ] || { echo "pv/data not empty: stop"; exit 1; }
  rm -rf "$PV/pipeline" "$PV/regions" "$PV/world.json" || exit 1
fi
mkdir -p "$PV/data" || exit 1
git -C "$W" archive "$commit" pipeline regions world.json | tar -x -C "$PV" || exit 1
MSYS_NO_PATHCONV=1 cmd /c mklink /J "$(cygpath -w "$PV/data/cache")" "C:\\source\\vuckfield\\data\\cache" || exit 1
[ -d "$PV/data/cache/textures" ] || { echo "no junction"; exit 1; }
for d in "$W"/build/regions/*/; do
  r=$(basename "$d")
  mkdir -p "$PV/build/regions/$r" && cp "$d/alignment.json" "$PV/build/regions/$r/" || exit 1
done
[ -d "$PV/build/textures" ] || cp -r "$W/build/textures" "$PV/build/textures" || exit 1
cd "$PV/pipeline" || exit 1
PYTHONPATH="$PV/pipeline" "$W/pipeline/.venv/Scripts/python" "$S/whichvf.py" "$PV/pipeline" || exit 1
if [ $# -eq 0 ]; then
  PYTHONPATH="$PV/pipeline" VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$W/pipeline/.venv/Scripts/python" -m vuckfield build changed --jobs "$jobs" || exit 1
else
  for r in "$@"; do
    PYTHONPATH="$PV/pipeline" VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$W/pipeline/.venv/Scripts/python" -m vuckfield build "$r" || exit 1
  done
fi
echo "pv159 done"
