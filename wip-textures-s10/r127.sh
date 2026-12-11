#!/bin/sh
# #127 step 2 preview: the camera file's views (from/look BNG; heights over the drawn ground unless "aod") from a build
# root (holds regions/ and world/) into an out dir; $3: an optional before dir to pair with.
# usage: sh r127.sh <build root> <out dir> [<before dir>]
cd /c/source/vuckfield-textures/pipeline || exit 1
PAIR=""
[ -n "$3" ] && PAIR="--pair $3 --labels before,after"
exec .venv/Scripts/python -I tools/render_glb.py --build "$1" --region town-centre,nursery-lane,ringles-cross \
  $(cat /c/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s10/cams127.args) \
  --out "$2" $PAIR
