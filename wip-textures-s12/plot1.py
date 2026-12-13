"""#100: one building's roof faces, caps and open cap edges, top-down, to a png.
usage: python -I plot1.py <code root> <capture.pkl> <way id> <out.png> [zoom: cx cy half (BNG)]"""
import math
import pickle
import sys
from collections import Counter
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
O = (region.origin_e, region.origin_n)
way = next(w for w in ways if w.id == int(sys.argv[3]))
roof = meshes.building_roof(way, surface, fitted)
_, wings, faces = roofs._local_roof(way.polygon(), roof, O)
slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [k for _, _, k in faces])
caps = roofs.ridge_caps(way.polygon(), roof, O)
fig, ax = plt.subplots(figsize=(11, 11))
for i, (s, pl) in enumerate(slopes):
    for q in shapely.get_parts(s):
        x, y = q.exterior.xy
        ax.fill(np.asarray(x) + O[0], np.asarray(y) + O[1], alpha=0.15)
        ax.plot(np.asarray(x) + O[0], np.asarray(y) + O[1], "k-", lw=0.5)
        c = q.representative_point()
        ax.text(c.x + O[0], c.y + O[1], f"{i}\n{math.degrees(math.atan(math.hypot(pl[1], pl[2]))):.0f}", fontsize=7)
V, F, UV = caps.verts, caps.faces, caps.uv
t = V[F]
n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
top = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
for tri in t[top]:
    ax.fill(tri[:, 0] + O[0], tri[:, 1] + O[1], color="orange", alpha=0.35, lw=0)
for tri in t[~top]:
    ax.plot(tri[:, 0] + O[0], tri[:, 1] + O[1], "g-", lw=0.4)
key = {}
idx = np.array([key.setdefault(tuple(np.round(p, 5)), i) for i, p in enumerate(V)])
FF = idx[F]
edges = Counter()
for f in FF:
    for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
        edges[(min(a, b), max(a, b))] += 1
for (a, b), c in edges.items():
    if c == 1:
        ax.plot([V[a, 0] + O[0], V[b, 0] + O[0]], [V[a, 1] + O[1], V[b, 1] + O[1]], "r-", lw=1.2)
cr = roofs._creases(slopes)
for i, segs in cr.items():
    for a, b in segs:
        ax.plot([a[0] + O[0], b[0] + O[0]], [a[1] + O[1], b[1] + O[1]], "b-", lw=0.6)
if len(sys.argv) > 5:
    cx, cy, h = (float(v) for v in sys.argv[5:8])
    ax.set_xlim(cx - h, cx + h)
    ax.set_ylim(cy - h, cy + h)
ax.set_aspect("equal")
ax.set_title(f"{region.id} {way.id} {roof.shape} wings {len(roof.wings)}: red = edges of one cap triangle, blue = creases")
fig.savefig(sys.argv[4], dpi=110)
