"""Preview only (#127 step 2, before town's paved_by): a copy of build/ whose roads.glb paving is split into its top
and its skirt; the top drawn as <top> ("footway", "paving" or "path"), the skirt as the kerb, with the worktree's
textures.py and photos.py, the new sets read from <cand dir> (NOT data/cache/textures: a file there makes every
region of every worktree stale; the other sets are copied in beside them), and the footway's wear.
The build must have been made with the WIP's kerb_uv on the skirt (UVs in metres / the paving tile).

usage: python -I retex127b.py <repo> <cand dir> <out build dir> <top> [region ...]"""
import shutil
import sys
from pathlib import Path

import numpy as np
import trimesh

root, cand, out, top_name = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
only = sys.argv[5:]
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import build, ground, meshes, photos, textures  # noqa: E402
from vuckfield.region import Region  # noqa: E402

orig = root / "data" / "cache" / "textures"
for d in orig.iterdir():  # every other set beside the candidates (copies: the cache is shared)
    if d.is_dir() and not (cand / d.name).exists():
        shutil.copytree(d, cand / d.name)
photos.TEXTURES_DIR = cand
photos.clear_caches()
textures.clear_caches()
for n in (top_name, "kerb"):
    assert textures.is_photo(n), f"{n} is not photographic with {cand}"
PAVING_TILE = textures.FLAT["paving"]  # what the build's paving UVs were divided by

src = root / "build"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(src / "regions", out / "regions")
shutil.copytree(src / "world", out / "world")


def piece(g, faces_mask):
    f = np.asarray(g.faces)[faces_mask]
    used, inv = np.unique(f.ravel(), return_inverse=True)
    m = trimesh.Trimesh(np.asarray(g.vertices)[used], inv.reshape(-1, 3), process=False)
    return m, np.asarray(g.visual.uv, np.float64)[used]


for rdir in sorted((out / "regions").iterdir()):
    if only and rdir.name not in only:
        continue
    r = Region.load(rdir.name)
    p = rdir / "roads.glb"
    scene = trimesh.load(p, force="scene", process=False)
    parts = []
    for node in sorted(scene.graph.nodes_geometry, key=lambda s: int(s.rsplit("_", 1)[-1])):
        _, gname = scene.graph[node]
        g = scene.geometry[gname]
        name = getattr(getattr(g.visual, "material", None), "name", "")
        if name != "M_paving":
            parts.append(g)
            continue
        side = np.abs(g.face_normals[:, 1]) < 0.1
        for mask, mat in ((~side, top_name), (side, "kerb")):
            m, uv = piece(g, mask)
            uv_m = uv * PAVING_TILE
            m.visual = trimesh.visual.TextureVisuals(uv=uv_m / np.asarray(meshes._tile(mat), float),
                                                     material=meshes._material(mat))
            parts.append(m)
    ground.wear(parts, r)
    build._export(parts, p, "Roads")
    print(rdir.name, "re-textured:", top_name, "+ kerb", flush=True)
