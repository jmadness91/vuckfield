"""#100: one building's open cap edges (capm's rule), each with its ends (local m), heights over the roof, and the
triangle it belongs to (top or side). usage: python -I open1.py <code root> <capture.pkl> <way id>"""
import pickle
import sys
from collections import Counter
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Point  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
O = (region.origin_e, region.origin_n)
way = next(w for w in ways if w.id == int(sys.argv[3]))
roof = meshes.building_roof(way, surface, fitted)
_, _, faces = roofs._local_roof(way.polygon(), roof, O)
polys = [f for f, _, _ in faces]
tree = shapely.STRtree(polys)
caps = roofs.ridge_caps(way.polygon(), roof, O)
V, F = caps.verts, caps.faces
t = V[F]
n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
top = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
key = {}
idx = np.array([key.setdefault(tuple(np.round(p, 5)), i) for i, p in enumerate(V)])
FF = idx[F]
edges, tri_of = Counter(), {}
for ti, f in enumerate(FF):
    for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
        edges[(min(a, b), max(a, b))] += 1
        tri_of[(min(a, b), max(a, b))] = ti


def over(p):
    zs = [roofs._plane_z(faces[j][1], p[:2]) for j in tree.query(Point(p[:2]).buffer(2e-3))
          if polys[j].distance(Point(p[:2])) <= 2e-3]
    below = [zz for zz in zs if zz <= p[2] + 3e-3]
    return p[2] - max(below) if below else np.nan


open_all = [(i, j) for (i, j), c in edges.items() if c == 1]
A = np.array([V[i] for i, j in open_all]).reshape(-1, 3)
B = np.array([V[j] for i, j in open_all]).reshape(-1, 3)
for k, (i, j) in enumerate(open_all):
    hi, hj = over(V[i]), over(V[j])
    if not (max(hi, hj) > 3e-3):
        continue
    P = V[i] + np.array([0.25, 0.5, 0.75])[:, None] * (V[j] - V[i])
    AB = B - A
    L2 = np.maximum((AB ** 2).sum(1), 1e-18)
    ok = True
    for pt in P:
        tt = np.clip(((pt - A) * AB).sum(1) / L2, 0, 1)
        dd = np.linalg.norm(A + tt[:, None] * AB - pt, axis=1)
        dd[k] = np.inf
        if dd.min() >= 5e-4:
            ok = False
    if ok:
        continue
    print(f"open {np.linalg.norm(V[i] - V[j]):.3f} m  {np.round(V[i], 3).tolist()} -> {np.round(V[j], 3).tolist()}"
          f"  over roof {hi:.3f} {hj:.3f}  {'top' if top[tri_of[(i, j)]] else 'side'}")
