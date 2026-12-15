#!/bin/sh
# More regions in the existing preview copy (pvpar.sh made it; nothing is wiped): `build <region>` for each, <jobs> at
# a time, logging to pv/build/logs/<region>.log.
#   sh pvmore.sh <jobs> <region>...
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s18"
W=/c/source/vuckfield-textures
PV="${PV:-$S/pv}"
jobs=$1; shift
[ -d "$PV/data/cache/textures" ] || { echo "no copy (pvpar.sh first)"; exit 1; }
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
[ "$fail" -eq 0 ] && echo "pvmore done" || { echo "pvmore FAILED"; exit 1; }
