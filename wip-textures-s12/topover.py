"""Reviewer #100: cap top faces that overlap in plan (drawn twice: z-fighting), per building in a caps pickle; and,
for one building, the overlapping pairs. usage: python -I topover.py caps.pkl [wid]"""
import pickle
import sys

import numpy as np
import shapely

D = pickle.load(open(sys.argv[1], "rb"))
for wid, d in D.items():
    if len(sys.argv) > 2 and wid != int(sys.argv[2]):
        continue
    V, F, UV = d["caps"]
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    top = np.flatnonzero(nn[:, 2] > 0.2)
    polys = [shapely.Polygon(t[k][:, :2]) for k in top]
    s = sum(p.area for p in polys)
    u = shapely.union_all([p.buffer(0) for p in polys]).area
    print(wid, "top faces", len(top), "summed plan area", round(s, 4), "union", round(u, 4), "overlap", round(s - u, 4))
    if len(sys.argv) > 2:
        tree = shapely.STRtree(polys)
        for a in range(len(polys)):
            for b in tree.query(polys[a], predicate="intersects"):
                if b <= a:
                    continue
                ov = polys[a].intersection(polys[b]).area
                if ov > 1e-4:
                    za, zb = t[top[a]][:, 2], t[top[b]][:, 2]
                    print("   faces", top[a], top[b], "overlap", round(ov, 4), "z", np.round(za, 3).tolist(),
                          np.round(zb, 3).tolist(), "xy", np.round(t[top[a]][:, :2].mean(0), 2).tolist())
