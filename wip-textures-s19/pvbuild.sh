#!/bin/sh
# Build named regions in an existing archive copy (mkcopy.py's), <jobs> at a time, each logging to <copy>/build/logs.
#   sh pvbuild.sh <copy dir> <jobs> <region>...
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s19"
W=/c/source/vuckfield-textures
PV=$1; jobs=$2; shift; shift
mkdir -p "$PV/build/logs" || exit 1
cd "$PV/pipeline" || exit 1
PYTHONPATH="$PV/pipeline" "$W/pipeline/.venv/Scripts/python" "$S/whichvf.py" "$PV/pipeline" || exit 1
running=0
for r in "$@"; do
  ( PYTHONPATH="$PV/pipeline" VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$W/pipeline/.venv/Scripts/python" -m vuckfield build "$r" > "$PV/build/logs/$r.log" 2>&1 && echo "built $r" || { echo "FAILED $r"; exit 1; } ) &
  running=$((running + 1))
  if [ "$running" -ge "$jobs" ]; then wait -n 2>/dev/null || wait; running=$((running - 1)); fi
done
wait
fail=0
for r in "$@"; do [ -f "$PV/build/regions/$r/manifest.json" ] || { echo "no manifest: $r"; fail=1; }; done
[ "$fail" -eq 0 ] && echo "pvbuild done" || { echo "pvbuild FAILED"; exit 1; }
