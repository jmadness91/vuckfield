"""Refit roofs as fit_roof does, around no shift and around the best shift within WIDE m (reach.py's), and print both.

usage: python -I fit_at.py <checkout> <bm pkl> WIDE id [id ...]
"""
import pickle
import sys
from pathlib import Path

import numpy as np

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import roofs, sources  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
ways, region, surface = args[:3]
fitted = args[3] if len(args) > 3 else kwargs.get("fitted", {})
WIDE = float(sys.argv[3])
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))


def desc(r, poly):
    if r is None:
        return "None"
    got = roofs.roof_samples(way, dtm, dsm, at)
    s = f"{r.shape} eave {r.eave:.2f} rise {r.rise:.2f} | " + "; ".join(
        f"{w.shape} {w.eave:.2f}+{w.rise:.2f} hw {w.frame.hw:.2f} hl {w.frame.hl:.2f}" for w in r.wings)
    if got is not None:
        pts, h, ground, (dx, dy) = got
        z = roofs.drawn_z(r, poly, pts[:, 0], pts[:, 1])[0] - r.ground
        s += f" | rms {np.sqrt(np.mean(np.minimum((z - h) ** 2, 1.0))):.2f} at ({dx:+.2f},{dy:+.2f})"
    return s


for wid in map(int, sys.argv[4:]):
    way = next(w for w in ways if w.id == wid)
    poly = way.polygon()
    roofs.LOCAL_SHIFT_M, old = WIDE, roofs.LOCAL_SHIFT_M
    wide = roofs._local_offset(way, dtm, dsm)
    roofs.LOCAL_SHIFT_M = old
    print(wid, way.tags.get("building"), "drawn:", desc(fitted.get(wid), poly) if (at := (0.0, 0.0)) else "")
    at = (0.0, 0.0)
    print("   refit here:", desc(roofs.fit_roof(way, dtm, dsm), poly))
    at = wide
    print(f"   refit around ({wide[0]:+.2f},{wide[1]:+.2f}):", desc(roofs.fit_roof(way, dtm, dsm, shift=wide), poly))
