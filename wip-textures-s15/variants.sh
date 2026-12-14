#!/bin/sh
# Render crownview for named variants: sh variants.sh "<label>|<VARIANT>" ...  (pipeline = the worktree)
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s15"
PY=/c/source/vuckfield-textures/pipeline/.venv/Scripts/python
for lv in "$@"; do
  label=${lv%%|*}; var=${lv#*|}
  VARIANT="$var" $PY -I "$S/crownview.py" /c/source/vuckfield-textures/pipeline "$S/cv/$label" > "$S/cv-$label.log" 2>&1 || { echo "FAIL $label"; exit 1; }
  echo "done $label"
done
