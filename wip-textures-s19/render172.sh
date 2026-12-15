#!/bin/sh
# #172 preview: Nursery Lane's drives before (the worktree's build: main) and after (pv172's build: the change), paired.
#   sh render172.sh before|after
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s19"
W=/c/source/vuckfield-textures
PY="$W/pipeline/.venv/Scripts/python"
which=$1
OUT="$S/r172/$which"
if [ "$which" = before ]; then BUILD="$W/build"; else BUILD="$S/pv172/build"; fi
cd "$W/pipeline" || exit 1
CAMS="--from 547612,119600,1.7 --look 547618.5,119605.5,0.3 --name drive-from-the-lane
      --from 547611.5,119630.6,1.0 --look 547607.0,119631.1,0.5 --name van-drive-low
      --from 547607.5,119619.0,1.4 --look 547603.0,119615.6,0.2 --name supermini-drive-side
      --from 547612,119585,1.7 --look 547606,119640,0.3 --name drives-up-the-lane
      --from 547630,119595,25 --look 547606,119625,0 --name drives-from-the-air"
PAIR=""
[ "$which" = before ] || PAIR="--pair $S/r172/before --labels main,#172"
"$PY" -I tools/render_glb.py --build "$BUILD" --region nursery-lane --out "$OUT" $PAIR $CAMS || exit 1
echo "render172 $which done"
