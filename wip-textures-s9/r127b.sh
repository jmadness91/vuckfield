#!/bin/sh
# #127 step 2 preview: town-centre's and nursery-lane's street viewpoints from a build dir; $3: an optional --pair dir.
# usage: sh r127b.sh <build dir> <out dir> [<before dir>] [<labels>]
cd /c/source/vuckfield-textures/pipeline || exit 1
PAIR=""
[ -n "$3" ] && PAIR="--pair $3 --labels ${4:-before,after}"
exec .venv/Scripts/python -I tools/render_glb.py --build "$1" --region town-centre,nursery-lane \
  --viewpoint high-street-shops --viewpoint high-street-mid --viewpoint holy-cross \
  --viewpoint nursery-lane --viewpoint highlands-pub \
  --from 547183.8,121449.4,45.10aod --look 547197.9,121435.2,40.23aod --name church-street-along \
  --out "$2" $PAIR
