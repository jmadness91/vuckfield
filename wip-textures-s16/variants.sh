#!/bin/sh
# Render each named ripple variant (rip/<name>.png) on town-centre's water, paired with the before.
#   sh variants.sh A C ...
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s16"
cd /c/source/vuckfield-textures/pipeline || exit 1
for v in "$@"; do
  .venv/Scripts/python -I "$S/prev156.py" ../build/regions/town-centre/water.glb "$S/pbuild/regions/town-centre/water.glb" "$S/rip/$v.png" ../build/regions/town-centre/manifest.json || exit 1
  .venv/Scripts/python -I tools/render_glb.py --region town-centre --build "$S/pbuild" \
    --from 547238,120893,1.7 --look 547262,120905,0.3 --name bridge-side \
    --from 547276,120911.5,1.7 --look 547177,120885.5,0.3 --name from-the-bridge \
    --from 547100,120873,1.7 --look 546980,120850,0.3 --name river-uck \
    --out "$S/r/$v" --pair "$S/r/before" --labels "main,$v" > "$S/r/$v.log" 2>&1 || exit 1
  echo "$v done"
done
