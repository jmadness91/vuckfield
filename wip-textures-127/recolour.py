"""Preview only: a copy of build/ whose terrain.glbs are re-coloured with the current ground.py and textures.py, the
woods' litter set to R,G,B (textures.COVERS["wood"], in this process only). Nothing else changes; the surround is
kept as built. (From wip/textures-ground-scripts' recolour.py.)

usage: python -I recolour.py <repo> <out build dir> <R,G,B> [region ...]"""
import shutil
import sys
from pathlib import Path

import trimesh

root, out, rgb = Path(sys.argv[1]), Path(sys.argv[2]), tuple(int(c) for c in sys.argv[3].split(","))
only = sys.argv[4:]
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import build, ground, sources, textures  # noqa: E402
from vuckfield.region import Region  # noqa: E402

textures.COVERS["wood"] = rgb
src = root / "build"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(src / "regions", out / "regions")
shutil.copytree(src / "world", out / "world")
for rdir in sorted((out / "regions").iterdir()):
    if only and rdir.name not in only:
        continue
    r = Region.load(rdir.name)
    scene = trimesh.load(rdir / "terrain.glb", force="scene", process=False)
    (g,) = scene.geometry.values()
    e, n = g.vertices[:, 0] + r.origin_e, -g.vertices[:, 2] + r.origin_n
    gr = ground.for_region(r, sources.fetch_osm(r))
    g.visual.vertex_attributes["color"] = gr.colours(e, n)
    build._export([g], rdir / "terrain.glb", "Terrain")
    print(rdir.name, "recoloured", rgb, flush=True)
