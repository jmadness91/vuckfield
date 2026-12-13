"""#100: one building's cap apex edges (top triangles' edges with v = 0 at both ends), deduplicated as capm does.
usage: python -I apex1.py <code root> <capture.pkl> <way id>"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
O = (region.origin_e, region.origin_n)
way = next(w for w in ways if w.id == int(sys.argv[3]))
roof = meshes.building_roof(way, surface, fitted)
caps = roofs.ridge_caps(way.polygon(), roof, O)
V, F, UV = caps.verts, caps.faces, caps.uv
t = V[F]
n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
top = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
hi = np.abs(UV[:, 1]) < 1e-4
seen = {}
for f in F[top]:
    for k in range(3):
        a, b = f[k], f[(k + 1) % 3]
        if hi[a] and hi[b] and np.linalg.norm(V[a, :2] - V[b, :2]) > 1e-3:
            seen[tuple(sorted((tuple(np.round(V[a], 3)), tuple(np.round(V[b], 3)))))] = (V[a], V[b])
rows = sorted((float(np.linalg.norm(b[:2] - a[:2])), np.round(a[:2], 2).tolist(), np.round(b[:2], 2).tolist(),
               round(float(a[2]), 3), round(float(b[2]), 3)) for a, b in seen.values())
print(len(rows), "segments", round(sum(r[0] for r in rows), 3), "m")
for r in rows:
    print(" ", r)
