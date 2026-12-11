#!/bin/sh
# Render #106's cameras (106-courses.json's from/look, BNG; render_glb's --camera strings use another origin than
# cameras.py's) from a build dir into an out dir; $3: an optional --pair dir.
# usage: sh r106.sh <build dir> <out dir> [<before dir>]
cd /c/source/vuckfield-textures/pipeline || exit 1
PAIR=""
[ -n "$3" ] && PAIR="--pair $3 --labels before,after"
exec .venv/Scripts/python -I tools/render_glb.py --build "$1" --region town-centre,harlands,ringles-cross --no-trees \
  --from 547735.3,120725.8,32.65aod --look 547736.5,120719.4,31.45aod --name towncentre-459236763 \
  --from 547580.4,120870.6,30.52aod --look 547579.9,120864.1,29.32aod --name towncentre-522967733 \
  --from 547919.9,119555.3,52.85aod --look 547923.2,119549.7,51.65aod --name harlands-452836126 \
  --from 547831.0,120551.0,36.41aod --look 547824.6,120549.7,35.21aod --name harlands-454072596 \
  --from 548129.4,122175.3,41.42aod --look 548135.7,122173.9,40.22aod --name ringles-484605859 \
  --out "$2" $PAIR
