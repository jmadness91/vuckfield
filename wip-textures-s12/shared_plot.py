"""Reviewer #100: a house's shared roof (the change's shared_roofs result): slopes with ids and gradients, main's creases
(red, wide) and the change's (blue), plus the probe readings along the creases main has and the change not.
usage: python -I shared_plot.py <main root> <new root> <capsh capture.pkl> <new result.pkl> id out.png [cx cy half]"""
import importlib
import pickle
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402


def load_roofs(root):
    for k in [k for k in sys.modules if k == "vuckfield" or k.startswith("vuckfield.")]:
        del sys.modules[k]
    sys.path.insert(0, str(Path(root) / "pipeline"))
    m = importlib.import_module("vuckfield.roofs")
    sys.path.pop(0)
    assert Path(m.__file__).resolve().is_relative_to(Path(root).resolve()), m.__file__
    return m


d = pickle.load(open(sys.argv[3], "rb"))
got = pickle.load(open(sys.argv[4], "rb"))["roofs"]
wid = int(sys.argv[5])
way = next(w for w in d["args"][0] if w.id == wid)
poly, roof = way.polygon(), got[wid]
x0, y0 = poly.exterior.coords[0]
O = (float(round(x0)), float(round(y0)))
fig, ax = plt.subplots(figsize=(11, 11))
res = {}
for name, root, col, lw in (("main", sys.argv[1], "r-", 3.0), ("new", sys.argv[2], "b-", 1.0)):
    roofs = load_roofs(root)
    _, _, faces = roofs._local_roof(poly, roof, O)
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    cr = roofs._creases(slopes)
    res[name] = (slopes, cr, roofs)
    for segs in cr.values():
        for a, b in segs:
            ax.plot([a[0], b[0]], [a[1], b[1]], col, lw=lw)
slopes, cr_new, roofs = res["new"]
for i, (s, pl) in enumerate(slopes):
    for q in shapely.get_parts(s):
        x, y = q.exterior.xy
        ax.fill(x, y, alpha=0.15)
        ax.plot(x, y, "k-", lw=0.4)
        c = q.representative_point()
        ax.text(c.x, c.y, f"{i} g({pl[1]:.2f},{pl[2]:.2f}) a{q.area:.3f}", fontsize=7)
un = shapely.union_all([shapely.LineString([a, b]) for s in cr_new.values() for a, b in s])
for i, segs in res["main"][1].items():
    for a, b in segs:
        lost = shapely.LineString([a, b]).difference(un.buffer(1e-4))
        if lost.length > 0.02:
            js = [j for j, sj in res["main"][1].items() if j != i and any(np.allclose(a2, b) and np.allclose(b2, a)
                                                                           for a2, b2 in sj)]
            print("main-only crease", i, "-", js, "len", round(float(np.hypot(*(b - a))), 3), "not in change",
                  round(lost.length, 3), np.round(a, 3).tolist(), np.round(b, 3).tolist())
if len(sys.argv) > 7:
    cx, cy, h = (float(v) for v in sys.argv[7:10])
    ax.set_xlim(cx - h, cx + h)
    ax.set_ylim(cy - h, cy + h)
ax.set_aspect("equal")
ax.set_title(f"{wid} shared roof: red main's creases, blue the change's")
fig.savefig(sys.argv[6], dpi=100)
