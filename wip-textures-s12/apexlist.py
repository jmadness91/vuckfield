"""Reviewer #100: the cap apex edges (top faces, v = 0 both ends) along one plan line, both codes.
usage: python -I apexlist.py main.pkl new.pkl wid x0 y0 x1 y1"""
import pickle
import sys

import numpy as np
import shapely

wid = int(sys.argv[3])
line = shapely.LineString([(float(sys.argv[4]), float(sys.argv[5])), (float(sys.argv[6]), float(sys.argv[7]))])
for f in sys.argv[1:3]:
    d = pickle.load(open(f, "rb"))[wid]
    V, F, UV = d["caps"]
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    hi = np.abs(UV[:, 1]) < 1e-4
    print("==", f)
    for k in np.flatnonzero(nn[:, 2] > 0.2):
        fc = F[k]
        for j in range(3):
            a, b, c = fc[j], fc[(j + 1) % 3], fc[(j + 2) % 3]
            if hi[a] and hi[b] and np.linalg.norm(V[a, :2] - V[b, :2]) > 1e-3:
                s = shapely.LineString([V[a, :2], V[b, :2]])
                if s.distance(line) < 1e-3 and s.length > 0.05:
                    e, w = V[b, :2] - V[a, :2], V[c, :2] - V[a, :2]
                    side = np.sign(e[0] * w[1] - e[1] * w[0])
                    print("  face", k, np.round(V[a], 4).tolist(), "->", np.round(V[b], 4).tolist(),
                          "third vertex side", side, "uv v of third", round(float(UV[c, 1]), 4))
