"""Reviewer #100: a building's cap apex edges (top faces' edges with v = 0 at both ends, as capm reads them): their
summed plan length (each plan segment once, capm's key), the length of their union, and the crease length; and the
apex edges off every crease. usage: python -I apexcheck.py main.pkl new.pkl wid"""
import pickle
import sys

import numpy as np
import shapely

for path in sys.argv[1:3]:
    d = pickle.load(open(path, "rb"))[int(sys.argv[3])]
    V, F, UV = d["caps"]
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    top = nn[:, 2] > 0.2
    hi = np.abs(UV[:, 1]) < 1e-4
    seen = {}
    for f in F[top]:
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            if hi[a] and hi[b] and np.linalg.norm(V[a, :2] - V[b, :2]) > 1e-3:
                key = tuple(sorted((tuple(np.round(V[a, :2], 3)), tuple(np.round(V[b, :2], 3)))))
                seen[key] = (V[a, :2], V[b, :2])
    segs = [shapely.LineString([a, b]) for a, b in seen.values()]
    total = sum(s.length for s in segs)
    union = shapely.union_all(segs)
    cr = shapely.union_all([shapely.LineString([a, b]) for s in d["creases"].values() for a, b in s])
    off = union.difference(cr.buffer(1e-3))
    print(path, "apex summed", round(total, 3), "union", round(union.length, 3), "crease union", round(cr.length, 3),
          "apex off the creases", round(off.length, 3))
    for g in shapely.get_parts(off):
        if g.length > 0.05:
            c = np.asarray(g.coords)
            print("    off", round(g.length, 3), np.round(c[0], 3).tolist(), np.round(c[-1], 3).tolist())
