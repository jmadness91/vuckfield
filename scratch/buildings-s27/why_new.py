"""For roofs D183.1 newly fits (or loses): the 1 m search's best cover and plateau, the reach's, roof_samples' cover
(inset 1 m, over 1.5 m) at each, the point cloud's BUILDING share at each, and the outline's tags.

usage: python -I why_new.py <checkout> <bm pkl> id [id ...]
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import outlines, roofs, sources  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
if sys.argv[2].endswith('.pkl'):
    args, kwargs = pickle.load(open(sys.argv[2], "rb"))
    ways, region = args[0], args[1]
else:  # a region id: its buildings as roof_report reads them
    sys.path.insert(0, str(checkout / "pipeline" / "tools"))
    import roof_report as rr
    region, _, _, ways = rr.region_buildings(sys.argv[2])
pc = outlines.load(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
by_id = {w.id: w for w in ways}


def bshare(poly, at):
    x0, y0, x1, y1 = poly.bounds
    xs, ys = np.meshgrid(np.arange(x0 + 0.125, x1, 0.25), np.arange(y0 + 0.125, y1, 0.25))
    m = shapely.contains_xy(poly, xs, ys)
    return float((pc.at(xs[m] + at[0], ys[m] + at[1]) == outlines.BUILDING).mean()) if m.any() else float("nan")


def fit_cover(w, at):
    pts = footprint_samples(w, inset=roofs.FIT_INSET_M)
    if len(pts) < 6:
        pts = footprint_samples(w, inset=0.5)
    h = dsm.sample(pts[:, 0] + at[0], pts[:, 1] + at[1]) - dtm.sample(pts[:, 0] + at[0], pts[:, 1] + at[1])
    return float((h > roofs.ROOF_SAMPLE_MIN_M).mean())


for wid in map(int, sys.argv[3:]):
    w = by_id.get(wid)
    if w is None:
        print(wid, "not in this capture")
        continue
    pts = footprint_samples(w, inset=0.5)
    dxs, dys, s = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.LOCAL_SHIFT_M)
    top = s.max()
    pl = s >= top - 0.02
    near = (float(dxs[pl].mean()), float(dys[pl].mean()))
    at = roofs._local_offset(w, dtm, dsm)
    print(f"{wid} {w.tags} area {w.polygon().area:.0f}\n   near top {top:.2f} at ({near[0]:+.2f},{near[1]:+.2f}) "
          f"fit cover {fit_cover(w, near):.2f} BUILDING {bshare(w.polygon(), near):.2f} | read at ({at[0]:+.2f},"
          f"{at[1]:+.2f}) fit cover {fit_cover(w, at):.2f} BUILDING {bshare(w.polygon(), at):.2f} | BUILDING at 0 "
          f"{bshare(w.polygon(), (0.0, 0.0)):.2f}")
