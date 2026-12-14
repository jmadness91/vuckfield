#!/bin/sh
# Render every crownview scene for each named checkout, then compose the pairs.
#   sh cvall.sh <tag> <label=pipeline dir> ...   (writes cv/<label>/ and cv/pairs-<tag>/)
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s15"
PY=/c/source/vuckfield-textures/pipeline/.venv/Scripts/python
tag=$1; shift
args=""
for lp in "$@"; do
  label=${lp%%=*}; dir=${lp#*=}
  if [ ! -f "$S/cv/$label/under-large-tall.png" ] || [ "$label" = "new" ]; then
    $PY -I "$S/crownview.py" "$dir" "$S/cv/$label" || exit 1
  fi
  args="$args $label=$S/cv/$label"
done
mkdir -p "$S/cv/pairs-$tag"
for sc in under-large-tall medium-squat-10m medium-squat-20m medium-squat-40m small-tall-10m large-squat-30m; do
  $PY -I "$S/compose.py" "$S/cv/pairs-$tag/$sc.png" $sc $args || exit 1
done
