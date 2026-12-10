"""Preview only: a copy of build/ whose terrain.glbs are re-coloured (and re-textured) with the current ground.py and
textures.py, and its surround rebuilt; nothing else changes. Geometry, UVs and other files as built.
usage: python -I recolour.py <repo> <out build dir>"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import trimesh

root, out = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import build, ground, sources, surround, world  # noqa: E402
from vuckfield.region import Region  # noqa: E402

src = root / "build"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(src / "regions", out / "regions")
(out / "world").mkdir(parents=True)
shutil.copy(src / "world" / "manifest.json", out / "world" / "manifest.json")
for rid in json.loads((root / "world.json").read_text())["regions"]:
    r = Region.load(rid)
    scene = trimesh.load(src / "regions" / rid / "terrain.glb", force="scene", process=False)
    (g,) = scene.geometry.values()
    e, n = g.vertices[:, 0] + r.origin_e, -g.vertices[:, 2] + r.origin_n
    gr = ground.for_region(r, sources.fetch_osm(r))
    g.visual.vertex_attributes["color"] = gr.colours(e, n)
    build._export([g], out / "regions" / rid / "terrain.glb", "Terrain")
    print(rid, "recoloured", flush=True)
surround.build(out_dir=out / "world")
print("surround rebuilt")
