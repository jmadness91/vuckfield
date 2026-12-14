#!/bin/sh
# #158 Blender preview of the worktree's crowns on nursery-lane (158-leaf-cards.json's 5 cameras), paired with s13's
# render of main's crowns.   sh prev.sh <out tag>
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad"
PY=/c/source/vuckfield-textures/pipeline/.venv/Scripts/python
tag=${1:-after}
$PY -I "$S/textures-s15/prev158.py" /c/source/vuckfield-textures/build "$S/textures-s15/prevbuild" "$S/textures-s13/sets" || exit 1
cd /c/source/vuckfield-textures/pipeline || exit 1
$PY -I tools/render_glb.py --region nursery-lane --build "$S/textures-s15/prevbuild" \
  --from 547603.5,119592.2,1.7 --look 547614.5,119598.5,4 --name nursery-lane-small-trees \
  --from 547521.5,119962.0,1.7 --look 547526.8,119969.5,10 --name under-a-crown \
  --from 547535.3,119755.0,1.7 --look 547541.0,119795.0,9 --name eastbourne-road-crowns \
  --from 547630.0,119570.0,1.7 --look 547617.5,119553.5,6 --name conifer-sprays \
  --from 547560.0,119700.0,35 --look 547545.0,119800.0,8 --name crowns-air \
  --out "$S/textures-s15/render/$tag" --pair "$S/textures-s13/render/before" --labels "main,s15" --side
