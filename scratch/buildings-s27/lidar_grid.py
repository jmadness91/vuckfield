"""Print the LIDAR (DSM minus DTM) over one building on a 1 m grid in its frame (a along, b across), with the drawn
roof's height beside it.

usage: python -I lidar_grid.py <checkout> <bm pkl> <way id> [pad_m]
"""
import pickle
import sys
from pathlib import Path

import numpy as np

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes, roofs, sources  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
ways, region, surface = args[:3]
fitted = kwargs.get("fitted") or {}
wid = int(sys.argv[3])
pad = float(sys.argv[4]) if len(sys.argv) > 4 else 2.0
way = next(w for w in ways if w.id == wid)
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
roof = meshes.building_roof(way, surface, fitted)
poly = way.polygon()
F = roofs.Frame.of(poly)
print("frame: centre (%.2f, %.2f) u (%.3f, %.3f) hl %.2f hw %.2f" % (F.cx - region.origin_e, F.cy - region.origin_n,
                                                                    F.ux, F.uy, F.hl, F.hw))
print("roof ground %.2f" % roof.ground)
A = np.arange(-F.hl - pad, F.hl + pad + 0.01, 0.5)
B = np.arange(F.hw + pad, -F.hw - pad - 0.01, -0.5)
print("rows b (top = +b), cols a; LIDAR h over roof.ground; '*' inside outline")
print("      " + " ".join("%5.1f" % a for a in A))
for bb in B:
    x, y = F.from_ab(A, np.full_like(A, bb))
    h = dsm.sample(x, y) - roof.ground
    inside = [poly.contains(__import__("shapely").geometry.Point(px, py)) for px, py in zip(x, y)]
    print("%5.1f " % bb + " ".join(("%5.1f" % v) + ("*" if i else " ") for v, i in zip(h, inside)))
print()
print("drawn roof (drawn_z) on the same grid, inside only")
for bb in B:
    x, y = F.from_ab(A, np.full_like(A, bb))
    z, _ = roofs.drawn_z(roof, poly, x, y)
    print("%5.1f " % bb + " ".join("%5.1f " % v if np.isfinite(v) else "   .  " for v in np.asarray(z)))
