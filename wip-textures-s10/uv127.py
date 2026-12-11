"""#127 step 2 on built glbs: every skirt triangle's UVs (kerb, path, tarmac, landmark) against its top, as the drawn
mesh has them (after compact_uv): within a triangle u changes by the top's run between its corners, v is each corner's
depth under the top (to KERB_V_M); counts the triangles that break it, by material, and the worst.

usage: python -I uv127.py <build root> <region> [...]"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

root = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
from vuckfield import meshes, textures  # noqa: E402  (the caller's vuckfield)

for rid in sys.argv[2:]:
    d = root / "regions" / rid
    scene = trimesh.load(d / "roads.glb", force="scene", process=False)
    for files in [scene] + [trimesh.load(p, force="scene", process=False) for p in sorted(d.glob("landmark_*.glb"))]:
        for g in files.geometry.values():
            name = g.visual.material.name[2:]
            side = np.abs(g.face_normals[:, 1]) < 0.1
            if not side.any() or g.visual.uv is None:
                continue
            uv = np.asarray(g.visual.uv, float) * np.asarray(meshes._tile(name), float)
            v3 = np.asarray(g.vertices)
            f = g.faces[side]
            _, place = np.unique(np.round(v3[:, [0, 2]], 4), axis=0, return_inverse=True)
            place = place.ravel()
            top_y = np.full(place.max() + 1, -np.inf)
            np.maximum.at(top_y, place[f.ravel()], v3[f.ravel(), 1])
            bad_u = np.zeros(len(f), bool)
            worst = 0.0
            for i, j in ((0, 1), (1, 2), (0, 2)):
                a, b = f[:, i], f[:, j]
                same = place[a] == place[b]
                run = np.sqrt(((v3[a][:, [0, 2]] - v3[b][:, [0, 2]]) ** 2).sum(axis=1)
                              + (top_y[place[a]] - top_y[place[b]]) ** 2)
                du = np.abs(uv[a, 0] - uv[b, 0])
                err = np.where(same, du, np.abs(du - run))
                bad_u |= err > 1e-3
                worst = max(worst, float(err.max()))
            corners = np.unique(f.ravel())
            depth = np.minimum(top_y[place[corners]] - v3[corners, 1], textures.KERB_V_M * (1 - 1e-3))
            dv = np.abs(uv[corners, 1] - depth)
            print(f"{rid:14} {name:10} side tris {len(f):7}  u off >1 mm: {int(bad_u.sum()):5} (worst {worst:.4f} m)  "
                  f"v off >1 mm: {int((dv > 1e-3).sum()):5} of {len(corners)} corners (worst {dv.max():.4f})  "
                  f"uv max {np.abs(np.asarray(g.visual.uv)).max():.1f}  nan {int(np.isnan(uv).sum())}")
