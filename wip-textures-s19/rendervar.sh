#!/bin/sh
# #172 look: render a re-tinted copy (retint.py) of nursery-lane at three of render172's cameras, paired with the after.
#   sh rendervar.sh <var dir name>
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s19"
W=/c/source/vuckfield-textures
PY="$W/pipeline/.venv/Scripts/python"
v=$1
cd "$W/pipeline" || exit 1
CAMS="--from 547612,119600,1.7 --look 547618.5,119605.5,0.3 --name drive-from-the-lane
      --from 547611.5,119630.6,1.0 --look 547607.0,119631.1,0.5 --name van-drive-low
      --from 547630,119595,25 --look 547606,119625,0 --name drives-from-the-air"
"$PY" -I tools/render_glb.py --build "$S/$v/build" --region nursery-lane --out "$S/r172/$v" \
  --pair "$S/r172/after" --labels "photo as is,$v" $CAMS || exit 1
echo "rendervar $v done"
