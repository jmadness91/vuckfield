#!/bin/sh
# #127 step 3 preview: the camera file's views (cams3.args) from a build root (holds regions/ and world/) into an out
# dir; $3: an optional before dir to pair with.
# usage: sh r3.sh <build root> <out dir> [<before dir>]
cd /c/source/vuckfield-textures/pipeline || exit 1
PAIR=""
[ -n "$3" ] && PAIR="--pair $3 --labels before,after"
exec .venv/Scripts/python -I tools/render_glb.py --build "$1" --region town-centre,new-town,hempstead,ringles-cross \
  $(cat /c/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s11/cams3.args) \
  --out "$2" $PAIR
