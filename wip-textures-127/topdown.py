"""Top-down look at a region's tarmac vertex colours (no Blender): the wear alone, and the wear with a darker gutter
of strength G within W m of the carriageway's edge (the edge found from the mesh: edges of one top face only, not on
the region's box), each gouraud-shaded as the GPU interpolates them, times photos.TARMAC_MEAN.

usage: python -I topdown.py <repo> <build dir> <region> <E0,N0,size> <out.png> [G W]"""
import sys
from pathlib import Path

import numpy as np

root, bdir, rid, win, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], Path(sys.argv[5])
G, W = (float(sys.argv[6]), float(sys.argv[7])) if len(sys.argv) > 7 else (0.15, 0.5)
sys.path.insert(0, str(root / "pipeline"))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import trimesh  # noqa: E402
from matplotlib.tri import Triangulation  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from vuckfield import photos  # noqa: E402
from vuckfield.region import Region  # noqa: E402

r = Region.load(rid)
e0, n0, size = map(float, win.split(","))
scene = trimesh.load(bdir / "regions" / rid / "roads.glb", force="scene", process=False)
E, N, C, F = [], [], [], []
base = 0
for g in scene.geometry.values():
    if g.visual.material.name != "M_tarmac":
        continue
    v = np.asarray(g.vertices)
    f = np.asarray(g.faces)
    up = g.face_normals[:, 1] > 0.5
    f = f[up]
    E.append(v[:, 0] + r.origin_e)
    N.append(-v[:, 2] + r.origin_n)
    C.append(np.asarray(g.visual.vertex_attributes["color"])[:, 0] / 255.0)
    F.append(f + base)
    base += len(v)
E, N, C, F = np.concatenate(E), np.concatenate(N), np.concatenate(C), np.vstack(F)
# the carriageway's edge: the boundary of the union of its top triangles near the window (window edges aside)
import shapely  # noqa: E402

m = 15.0
cx = E[F].mean(axis=1)
cy = N[F].mean(axis=1)
sel = (cx > e0 - m) & (cx < e0 + size + m) & (cy > n0 - m) & (cy < n0 + size + m)
tris = shapely.polygons(np.stack([np.column_stack([E[F[sel, k]], N[F[sel, k]]]) for k in (0, 1, 2, 0)], axis=1))
area = shapely.union_all(shapely.buffer(tris[shapely.area(tris) > 1e-6], 1e-4)).buffer(-1e-4)
edge = area.boundary
pts = np.array([edge.interpolate(t).coords[0] for t in np.arange(0, edge.length, 0.1)])
d, _ = cKDTree(pts).query(np.column_stack([E, N]))
gut = 1 - G * np.clip(1 - d / W, 0, 1)
lin_mean = photos._srgb_to_linear(np.array(photos.TARMAC_MEAN[0]) / 255.0)
fig, axs = plt.subplots(1, 2, figsize=(16, 8), dpi=100)
for ax, col, title in ((axs[0], C, "wear"), (axs[1], C * gut, f"wear x gutter G={G} W={W} m")):
    srgb = photos._linear_to_srgb(lin_mean * col)
    ax.tripcolor(Triangulation(E, N, F), srgb, shading="gouraud", cmap="gray", vmin=0.2, vmax=0.45)
    ax.set_xlim(e0, e0 + size)
    ax.set_ylim(n0, n0 + size)
    ax.set_aspect("equal")
    ax.set_facecolor((0.3, 0.45, 0.25))
    ax.set_title(title)
fig.tight_layout()
fig.savefig(out)
print(out, "vertices", len(E), "edge m", round(edge.length), "near-edge share", float((d[sel.nonzero()[0][:0].size:] < W).mean()))
