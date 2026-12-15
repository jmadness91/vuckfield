#!/bin/sh
# Rebuild, in the archive copy arc183b (653e121's roofs.py copied in), the regions the reach's cover guard changes,
# one after another. Logs: S/build183c_<region>.log; a summary line per region in S/build183c.txt.
S=/c/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/buildings-s27
PY=/c/source/vuckfield-buildings/pipeline/.venv/Scripts/python
export VUCKFIELD_BLENDER='C:\nonexistent\blender.exe'
cd "$S/arc183b/pipeline" || exit 9
"$PY" -c "import vuckfield, vuckfield.roofs as r; print(vuckfield.__file__, r.REACH_COVER)" > "$S/build183c.txt" 2>&1
grep -q "arc183b" "$S/build183c.txt" || { echo "wrong vuckfield" >> "$S/build183c.txt"; exit 8; }
rc=0
for r in town-centre budletts harlands ringles-cross; do
  "$PY" -m vuckfield build "$r" > "$S/build183c_$r.log" 2>&1
  e=$?
  echo "$r exit $e $(date +%H:%M)" >> "$S/build183c.txt"
  [ $e -ne 0 ] && rc=1
done
exit $rc
