"""Reviewer #100: one building's slopes (ids, gradient), main's creases red and the change's blue, to a png.
usage: python -I plotcr.py main.pkl new.pkl wid out.png [cx cy half (local)]"""
import math
import pickle
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402

A, B = pickle.load(open(sys.argv[1], "rb")), pickle.load(open(sys.argv[2], "rb"))
wid = int(sys.argv[3])
fig, ax = plt.subplots(figsize=(11, 11))
for i, (s, pl) in enumerate(B[wid]["slopes"]):
    for q in shapely.get_parts(s):
        x, y = q.exterior.xy
        ax.fill(x, y, alpha=0.15)
        ax.plot(x, y, "k-", lw=0.4)
        c = q.representative_point()
        ax.text(c.x, c.y, f"{i} g({pl[1]:.2f},{pl[2]:.2f})", fontsize=7)
for d, col, lw in ((A, "r-", 3.0), (B, "b-", 1.0)):
    for segs in d[wid]["creases"].values():
        for a, b in segs:
            ax.plot([a[0], b[0]], [a[1], b[1]], col, lw=lw)
V, F = B[wid]["caps"][0], B[wid]["caps"][1]
t = V[F]
n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
top = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
for tri in t[top]:
    ax.fill(tri[:, 0], tri[:, 1], color="orange", alpha=0.3, lw=0)
if len(sys.argv) > 5:
    cx, cy, h = (float(v) for v in sys.argv[5:8])
    ax.set_xlim(cx - h, cx + h)
    ax.set_ylim(cy - h, cy + h)
ax.set_aspect("equal")
ax.set_title(f"{wid}: red main creases, blue the change's, orange the change's cap tops")
fig.savefig(sys.argv[4], dpi=100)
