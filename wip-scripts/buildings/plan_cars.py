"""A plan of nursery-lane's cars before and after: carriageway and paving grey, drives tan, main's cars red outlines,
the checkout's cars blue filled.

usage: python -I plan_cars.py <checkout> <capture.pkl> <main place json> <new place json> <out.png> [e0 n0 e1 n1]
"""
import json
import pickle
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402

checkout, cap = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(checkout / "pipeline"))
from vuckfield import cars  # noqa: E402

args, kwargs = pickle.load(open(cap, "rb"))
region, plan = args[0], args[1]
drives = []
cars.place(*args, **{**kwargs, "drives": drives})
box = [float(v) for v in sys.argv[6:10]] if len(sys.argv) > 9 else [547590, 119570, 547645, 119700]
win = shapely.box(*box)
fig, ax = plt.subplots(figsize=(8, 16))


def fill(geom, **kw):
    for g in shapely.get_parts(geom.intersection(win)):
        if g.geom_type == "Polygon":
            x, y = g.exterior.xy
            ax.fill(x, y, **kw)


fill(plan.roads_near, color="0.6")
fill(plan.paved_near, color="0.85")
for d in drives:
    fill(d, color="tan")
for path, kw in ((sys.argv[3], dict(fill=False, edgecolor="red", lw=1.5)), (sys.argv[4], dict(alpha=0.6, color="blue"))):
    for r in json.load(open(path))["cars"]:
        e, n = region.origin_e + r["x_cm"] / 100, region.origin_n - r["y_cm"] / 100
        yaw = np.radians(r["yaw_deg"])
        nose = np.array([np.cos(yaw), -np.sin(yaw)])
        _, length, width, *_ = cars.BODIES[r["body"]]
        g = cars.rectangle((e, n), nose, length, width)
        x, y = g.exterior.xy
        ax.fill(x, y, **kw) if "alpha" in kw else ax.plot(x, y, color=kw["edgecolor"], lw=kw["lw"])
ax.set_xlim(box[0], box[2])
ax.set_ylim(box[1], box[3])
ax.set_aspect("equal")
ax.set_title("cars: main red outline, D157.6 blue; drives tan")
fig.savefig(sys.argv[5], dpi=80, bbox_inches="tight")
print("wrote", sys.argv[5])
