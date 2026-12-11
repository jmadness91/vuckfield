"""A camera along a drawn surface: the tops of <material> within 15 m of (E, N) in a region's roads.glb, their main
direction (PCA of the triangle centres), and a from/look pair standing on it 8 m back, looking 12 m ahead.

usage: python -I spot127.py <build root> <region> <material> <E> <N>"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

root, rid, mat, e0, n0 = Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
d = root / "regions" / rid
o = json.loads((d / "manifest.json").read_text())["coordinates"]["origin_bng"]
pts = []
for g in trimesh.load(d / "roads.glb", force="scene", process=False).geometry.values():
    if g.visual.material.name != mat:
        continue
    up = g.face_normals[:, 1] > 0.5
    c = g.triangles_center[up]
    pts.append(np.column_stack([c[:, 0] + o["e"], o["n"] - c[:, 2]]))
p = np.vstack(pts)
near = p[np.hypot(p[:, 0] - e0, p[:, 1] - n0) < 15]
if len(near) < 5:
    raise SystemExit(f"{len(near)} triangles near")
c = near.mean(axis=0)
w, v = np.linalg.eigh(np.cov((near - c).T))
axis = v[:, -1]
print(f"centre {c[0]:.1f},{c[1]:.1f}  spread {np.sqrt(w[-1]):.1f} x {np.sqrt(w[0]):.1f} m  axis {axis.round(3)}")
f, look = c - 8 * axis, c + 12 * axis
print(f'"from": "{f[0]:.1f},{f[1]:.1f},1.7", "look": "{look[0]:.1f},{look[1]:.1f},0.3"')
