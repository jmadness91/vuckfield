#!/bin/sh
# #171 preview: each recreation ground before (the worktree's build: main) and after (pv/build: the change), paired.
#   sh render171.sh before|after <region>...
S="C:/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/textures-s18"
W=/c/source/vuckfield-textures
PY="$W/pipeline/.venv/Scripts/python"
which=$1; shift
OUT="$S/r171/$which"
if [ "$which" = before ]; then BUILD="$W/build"; else BUILD="$S/pv/build"; fi
cd "$W/pipeline" || exit 1
for r in "$@"; do
  case $r in
    west-park) CAMS="--from 546560,121103,1.7 --look 546504,121163,0.3 --name rec-west-park
                     --from 546590,121060,30 --look 546504,121163,0 --name rec-west-park-high";;
    forge-rise) CAMS="--from 547120,120300,1.7 --look 547174,120352,0.3 --name rec-victoria
                      --from 547060,120200,45 --look 547174,120352,0 --name rec-victoria-high";;
    ridgewood) CAMS="--from 547816,119359,1.7 --look 547773,119390,0.3 --name rec-ridgewood";;
    hempstead) CAMS="--from 547964,121262,1.7 --look 547927,121323,0.3 --name rec-hempstead";;
    harlands) CAMS="--from 547980,120358,1.7 --look 547927,120382,0.3 --name rec-harlands";;
    *) echo "no cameras for $r"; exit 1;;
  esac
  PAIR=""
  [ "$which" = before ] || PAIR="--pair $S/r171/before/$r --labels main,#171"
  "$PY" -I tools/render_glb.py --build "$BUILD" --region "$r" --out "$OUT/$r" $PAIR $CAMS || exit 1
done
echo "render171 $which done"
