"""Where two builds' terrain.glb (or any glb) differ: vertices only one has (rounded to 1 mm), their BNG bounding box,
and their height change against the nearest vertex of the other at the same x, z.

usage: python -I tercmp.py <A glb> <B glb> <origin e> <origin n>
"""
import sys

import numpy as np
import trimesh


def verts(path):
    scene = trimesh.load(path, force="scene")
    out = []
    for node in scene.graph.nodes_geometry:
        tf, gname = scene.graph[node]
        g = scene.geometry[gname]
        out.append(trimesh.transform_points(np.asarray(g.vertices, dtype=np.float64), tf))
    return np.unique(np.round(np.concatenate(out) * 1000).astype(np.int64), axis=0)


a, b = verts(sys.argv[1]), verts(sys.argv[2])
oe, on = float(sys.argv[3]), float(sys.argv[4])


def only(x, y):
    xv = x.view([("", x.dtype)] * 3).ravel()
    yv = y.view([("", y.dtype)] * 3).ravel()
    return x[~np.isin(xv, yv)]


oa, ob = only(a, b), only(b, a)
print(f"vertices: {len(a)} -> {len(b)}; only before {len(oa)}, only after {len(ob)}")
for name, o, other in (("only before", oa, b), ("only after", ob, a)):
    if not len(o):
        continue
    e, n = o[:, 0] / 1000 + oe, -o[:, 2] / 1000 + on
    print(f"{name}: E {e.min():.1f}..{e.max():.1f} N {n.min():.1f}..{n.max():.1f} z {o[:, 1].min() / 1000:.3f}.."
          f"{o[:, 1].max() / 1000:.3f}")
    # same x,z in the other build: the height change
    key = lambda v: v[:, 0] * 10**9 + v[:, 2]  # noqa: E731
    ko, kt = key(o), key(other)
    m = np.isin(ko, kt)
    if m.any():
        idx = {k: i for i, k in enumerate(kt)}
        dz = np.array([o[i, 1] - other[idx[k], 1] for i, k in enumerate(ko) if m[i]]) / 1000
        print(f"  {int(m.sum())} at an x,z the other has: dz {dz.min():+.3f}..{dz.max():+.3f}")
