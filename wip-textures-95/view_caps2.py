"""z-buffer views of one building's roof and caps (render_view's rasteriser). usage: python -I view_caps.py <cap dir>
<region> <out png> <way id>..."""
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, "C:/source/vuckfield-textures/pipeline/tools")
import render_view  # noqa: E402
from vuckfield import roofs as R_  # noqa: E402
from roof_shares_lib import faces_of  # noqa: E402

from vuckfield import meshes, roofs  # noqa: E402

cap, reg, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
ids = [int(x) for x in sys.argv[4:]]
d = pickle.load(open(cap / f"{reg}.pkl", "rb"))
ways, region, surface, fitted = d["args"][:4]
ox, oy = region.origin_e, region.origin_n
shots = []
for wid in ids:
    w = next(x for x in ways if x.id == wid)
    roof = meshes.building_roof(w, surface, fitted)
    _, _, faces = R_._local_roof(w.polygon(), roof, (ox, oy))
    tris, cols = [], []
    for poly, plane, k in faces:
        v2, f = roofs._triangulate(poly)
        v3 = np.column_stack([v2, R_._plane_z(plane, v2)])
        tris.append(v3[f])
        cols.append(np.tile([0.55, 0.55, 0.58], (len(f), 1)))
    cp = R_.ridge_caps(w.polygon(), roof, (ox, oy)); v, f = cp.verts, cp.faces
    if len(f):
        tris.append(v[f])
        cols.append(np.tile([0.75, 0.25, 0.15], (len(f), 1)))
    tris = np.concatenate(tris)
    cols = np.concatenate(cols)
    c = tris.reshape(-1, 3).mean(axis=0)
    span = np.ptp(tris.reshape(-1, 3)[:, :2], axis=0).max()
    for az in (35, 215):
        a = np.radians(az)
        eye = c + np.array([np.cos(a) * span * 0.9, np.sin(a) * span * 0.9, span * 0.55])
        shots.append(render_view.render(tris, cols, eye, c, size=(480, 360), hfov=60))
grid = np.concatenate([np.concatenate(shots[i:i + 2], axis=1) for i in range(0, len(shots), 2)], axis=0)
Image.fromarray(grid).save(out)
