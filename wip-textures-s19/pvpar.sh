#!/bin/sh
# Preview build of named regions in parallel: a git archive of <commit> in textures-s19/pv (pv.sh's setup: the shared
# data cache junctioned in, every region's alignment.json and the texture maps copied from the worktree's build), then
# `build <region>` for each, <jobs> at a time, each logging to pv/build/logs/<region>.log.
#   sh pvpar.sh <commit> <jobs> <region>...
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s19"
W=/c/source/vuckfield-textures
PV="${PV:-$S/pv}"
commit=$1; jobs=$2; shift; shift
if [ -e "$PV/data/cache" ]; then MSYS_NO_PATHCONV=1 cmd /c rmdir "$(cygpath -w "$PV/data/cache")" || exit 1; fi
if [ -d "$PV" ]; then
  [ -z "$(ls -A "$PV/data" 2>/dev/null)" ] || { echo "pv/data not empty: stop"; exit 1; }
  rm -rf "$PV/pipeline" "$PV/regions" "$PV/world.json" "$PV/build/regions" "$PV/build/world" || exit 1
fi
mkdir -p "$PV/data" "$PV/build/logs" || exit 1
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
fail=0
running=0
for r in "$@"; do
  ( PYTHONPATH="$PV/pipeline" VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$W/pipeline/.venv/Scripts/python" -m vuckfield build "$r" > "$PV/build/logs/$r.log" 2>&1 && echo "built $r" || { echo "FAILED $r"; exit 1; } ) &
  running=$((running + 1))
  if [ "$running" -ge "$jobs" ]; then wait -n 2>/dev/null || wait; running=$((running - 1)); fi
done
wait
for r in "$@"; do [ -f "$PV/build/regions/$r/manifest.json" ] || { echo "no manifest: $r"; fail=1; }; done
[ "$fail" -eq 0 ] && echo "pvpar done" || { echo "pvpar FAILED"; exit 1; }
