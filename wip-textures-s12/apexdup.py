"""Reviewer #100: where a building's cap apex edges overlap one another in plan without matching (capm counts both):
per top-face apex edge, its band side (the third vertex's side) and the overlap with others on the same side.
usage: python -I apexdup.py caps.pkl wid"""
import pickle
import sys

import numpy as np
import shapely

d = pickle.load(open(sys.argv[1], "rb"))[int(sys.argv[2])]
V, F, UV = d["caps"]
t = V[F]
n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
top = np.flatnonzero(nn[:, 2] > 0.2)
hi = np.abs(UV[:, 1]) < 1e-4
edges = []
for ti in top:
    f = F[ti]
    for k in range(3):
        a, b, c = f[k], f[(k + 1) % 3], f[(k + 2) % 3]
        if hi[a] and hi[b] and np.linalg.norm(V[a, :2] - V[b, :2]) > 1e-3:
            dd = V[b, :2] - V[a, :2]
            side = np.sign(np.array([-dd[1], dd[0]]) @ (V[c, :2] - V[a, :2]))
            edges.append((V[a], V[b], ti, side))
lines = [shapely.LineString([a[:2], b[:2]]) for a, b, _, _ in edges]
tree = shapely.STRtree(lines)
dup = 0.0
shown = 0
for i, (a, b, ti, side) in enumerate(edges):
    for j in tree.query(lines[i], predicate="dwithin", distance=1e-4):
        if j <= i:
            continue
        ov = lines[i].buffer(1e-4, cap_style="flat").intersection(lines[j]).length
        if ov > 1e-3:
            # same side or other side? compare direction-normalised sides
            a2, b2, tj, side2 = edges[j]
            same = np.dot(b[:2] - a[:2], b2[:2] - a2[:2]) > 0
            s2 = side2 if same else -side2
            if s2 == side:
                dup += ov
                if shown < 6:
                    shown += 1
                    print("same-side overlap", round(ov, 3), "faces", ti, tj, np.round(a[:2], 3).tolist(),
                          np.round(b[:2], 3).tolist(), "z", round(float(a[2]), 4), round(float(a2[2]), 4))
print("overlap of apex edges on the same side (m):", round(dup, 3), "of", len(edges), "apex edges")
