"""How many fitted roofs' LIDAR stands further from their outline than _local_offset's reach (LOCAL_SHIFT_M):
for each building in a captured building_meshes call, the share of its footprint over raised ground at the shift
fit_roof reads (within 1 m), and at the best shift within WIDE m; those gaining much by the wider search.

usage: python -I reach.py <checkout> <bm pkl> [WIDE] [ids...]
"""
import pickle
import sys
from pathlib import Path

import numpy as np

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes, roofs, sources  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
ways, region, surface = args[:3]
fitted = args[3] if len(args) > 3 else kwargs.get("fitted", {})
WIDE = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
show = set(map(int, sys.argv[4:]))
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))


def cover(pts, dx, dy):
    e, n = pts[:, 0] + dx, pts[:, 1] + dy
    return float(((dsm.sample(e, n) - dtm.sample(e, n)) > 2.0).mean())


rows = []
for w in ways:
    if w.id not in fitted or fitted[w.id].source != "lidar":
        continue
    pts = footprint_samples(w, inset=0.5)
    if len(pts) < 6:
        continue
    dx, dy = roofs._local_offset(w, dtm, dsm)
    c1 = cover(pts, dx, dy)
    old = roofs.LOCAL_SHIFT_M
    roofs.LOCAL_SHIFT_M = WIDE
    try:
        wx, wy = roofs._local_offset(w, dtm, dsm)
    finally:
        roofs.LOCAL_SHIFT_M = old
    cw = cover(pts, wx, wy)
    rows.append((cw - c1, w.id, c1, cw, (dx, dy), (wx, wy), fitted[w.id].shape, w.tags.get("building"),
                 w.polygon().area))
    if w.id in show:
        print("SHOW", rows[-1])
rows.sort(reverse=True)
n = len(rows)
for t in (0.05, 0.1, 0.2):
    k = sum(1 for r in rows if r[0] >= t and np.hypot(r[5][0] - r[4][0], r[5][1] - r[4][1]) > 0.5)
    print(f"{region.id}: gain >= {t}: {k} of {n} fitted lidar roofs")
for r in rows[:25]:
    g, wid, c1, cw, s1, sw, shape, kind, area = r
    print(f"{wid} {kind:10s} {area:6.1f} m2 {shape:8s} cover {c1:.2f} -> {cw:.2f} shift ({s1[0]:+.2f},{s1[1]:+.2f}) -> "
          f"({sw[0]:+.2f},{sw[1]:+.2f})")
