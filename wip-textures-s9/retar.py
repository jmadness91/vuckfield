"""Preview only (#127 step 1): a copy of build/ whose roads.glb and rail.glb tarmac takes the current textures.py and
photos.py (the set read from <cand dir>, NOT data/cache/textures: a new file there makes every region stale) and the
wear's vertex colours (ground.wear). Geometry as built; tarmac UVs rescaled from the old 4 m tile to TARMAC_TILE_M.

usage: python -I retar.py <repo> <cand dir> <out build dir> [region ...]"""
import shutil
import sys
from pathlib import Path

import numpy as np
import trimesh

root, cand, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
only = sys.argv[4:]
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import build, ground, meshes, photos, textures  # noqa: E402
from vuckfield.region import Region  # noqa: E402

import dataclasses  # noqa: E402
import os  # noqa: E402

if os.environ.get("VF_TARMAC_MEAN"):  # try a mean (R,G,B) and a wear (TARMAC_VARY) in this process only
    photos.TARMAC_MEAN = tuple(int(c) for c in os.environ["VF_TARMAC_MEAN"].split(","))
    photos.KINDS["tarmac"] = dataclasses.replace(photos.KINDS["tarmac"], colour=photos.TARMAC_MEAN)
if os.environ.get("VF_TARMAC_VARY"):
    textures.TARMAC_VARY = float(os.environ["VF_TARMAC_VARY"])
print("tarmac mean", photos.TARMAC_MEAN, "vary", textures.TARMAC_VARY, flush=True)
photos.TEXTURES_DIR = cand
# the other sets stay where they are: link their directories' files' paths through TEXTURES_DIR by copying the
# set's PhotoSet with an absolute-path lookup
orig = root / "data" / "cache" / "textures"
for sid in list(photos.SETS):
    if not (cand / sid).exists():
        (cand / sid).mkdir(parents=True)
        for f in (orig / sid).iterdir():
            shutil.copy2(f, cand / sid / f.name)
photos.clear_caches()
textures.clear_caches()
assert textures.is_photo("tarmac"), "the tarmac set is not available"
OLD_TILE = 4.0

src = root / "build"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(src / "regions", out / "regions")  # copy2: file times kept
shutil.copytree(src / "world", out / "world")
for rdir in sorted((out / "regions").iterdir()):
    if only and rdir.name not in only:
        continue
    r = Region.load(rdir.name)
    for name, prefix in (("roads.glb", "Roads"), ("rail.glb", "Rail")):
        p = rdir / name
        if not p.exists():
            continue
        scene = trimesh.load(p, force="scene", process=False)
        parts = []
        for node in sorted(scene.graph.nodes_geometry, key=lambda s: int(s.rsplit("_", 1)[-1])):
            _, gname = scene.graph[node]
            g = scene.geometry[gname]
            mat = getattr(g.visual, "material", None)
            if getattr(mat, "name", "") == "M_tarmac":
                uv = np.asarray(g.visual.uv, np.float64) * OLD_TILE / textures.TARMAC_TILE_M
                g.visual = trimesh.visual.TextureVisuals(uv=uv, material=meshes._material("tarmac"))
            elif getattr(mat, "name", "") == "M_platform_edge":  # its strip of tarmac is the procedural tarmac's
                g.visual = trimesh.visual.TextureVisuals(uv=np.asarray(g.visual.uv, np.float64),
                                                         material=meshes._material("platform_edge"))
            parts.append(g)
        if name == "roads.glb":
            ground.wear(parts, r)
        build._export(parts, p, prefix)
    print(rdir.name, "re-tarmacked", flush=True)
