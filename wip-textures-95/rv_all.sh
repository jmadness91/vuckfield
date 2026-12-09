#!/bin/sh
# The reviewer's crease measures on a geometry root, every region; prints one summary line per script and region.
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/1965774a-332c-4802-989b-d025841a437e/scratchpad/s4"
PY=/c/source/vuckfield-textures/pipeline/.venv/Scripts/python
export VROOT="$1"
cd "$S/rv" || exit 1
for r in forge-rise harlands hempstead new-barn-lane new-town nursery-lane ridgewood ringles-cross town-centre west-park; do
  "$PY" -I missing.py "$r" > "out_missing_$2_$r.json" 2>&1
  "$PY" -I kinds4.py "$r" > "out_kinds_$2_$r.json" 2>&1
  "$PY" -I onesided.py "$r" > "out_onesided_$2_$r.txt" 2>&1
done
echo done "$2"
