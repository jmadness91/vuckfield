"""Reviewer #100: what lies along one plan line of a building: slopes touching it (with their heights there), crease
segments on it, and cap faces over it (z range, top or not), for main and the change.
usage: python -I lineinfo.py main.pkl new.pkl wid x0 y0 x1 y1"""
import pickle
import sys

import numpy as np
import shapely

wid = int(sys.argv[3])
x0, y0, x1, y1 = (float(v) for v in sys.argv[4:8])
line = shapely.LineString([(x0, y0), (x1, y1)])
mid = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
for path in sys.argv[1:3]:
    d = pickle.load(open(path, "rb"))[wid]
    print("==", path, d["roof"].shape, "wings", len(d["roof"].wings))
    for i, (s, pl) in enumerate(d["slopes"]):
        if s.distance(line) < 1e-3:
            z = pl[0] + mid[0] * pl[1] + mid[1] * pl[2]
            print(f"   slope {i} area {s.area:.2f} g ({pl[1]:.3f},{pl[2]:.3f}) z at mid {z:.3f}"
                  f" covers mid {s.covers(shapely.Point(mid))} touches along {s.boundary.intersection(line.buffer(1e-3)).length:.2f}")
    for i, segs in d["creases"].items():
        for a, b in segs:
            sg = shapely.LineString([a, b])
            if sg.distance(line) < 1e-3 and sg.intersection(line.buffer(1e-3)).length > 0.05:
                print(f"   crease slope {i}: {np.round(a, 3).tolist()} -> {np.round(b, 3).tolist()}")
    V, F, UV = d["caps"]
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    near = [k for k in range(len(F)) if shapely.Polygon(t[k][:, :2]).buffer(1e-4).intersection(line).length > 0.05
            or shapely.LineString(t[k][:, :2]).distance(line) < 1e-4 and nn[k, 2] < 0.2]
    zs = sorted({round(float(z), 2) for k in near for z in t[k][:, 2]})
    print("   cap faces over it:", len(near), "top:", int(sum(nn[k, 2] > 0.2 for k in near)), "z values:", zs[:12])
