#!/bin/sh
# The reviewer's rev106m.py on the captures made with the hybrid's code (cap106): main's pipeline against the worktree's.
R="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/rev-textures-s9-106"
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s9"
PY=c:/source/vuckfield-textures/pipeline/.venv/Scripts/python
mkdir -p "$S/mh"
cd "$S" || exit 1
for reg in forge-rise new-barn-lane nursery-lane new-town harlands hempstead ridgewood west-park budletts ringles-cross town-centre; do
  "$PY" -I -W ignore "$R/rev106m.py" "$S/main106/pipeline" "$S/cap106/$reg.pkl" "$S/mh/$reg-main.pkl" || echo "FAIL main $reg"
  "$PY" -I -W ignore "$R/rev106m.py" "c:/source/vuckfield-textures/pipeline" "$S/cap106/$reg.pkl" "$S/mh/$reg-src.pkl" || echo "FAIL src $reg"
done
"$PY" -I "$R/sum106r.py" "$S/mh" > "$S/mh/sum.txt" 2>&1
echo ALLDONE
