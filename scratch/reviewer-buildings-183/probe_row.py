"""For given outlines: their footprint's raised share and roof heights (DSM - DTM percentiles, and absolute DSM 95th
percentile) read at shifts along a direction, and where D183.1 and main read them.

usage: python -I -B probe_row.py <copy> <cache dir> <region> <dx> <dy> <way id> [...]
(dx, dy: the unit step of the shifts probed, 0..6 steps)
"""
import sys
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
sys.path.insert(0, str(copy / "pipeline" / "tools"))
import numpy as np  # noqa: E402

import vuckfield  # noqa: E402
from vuckfield import region as region_mod  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
region_mod.CACHE_DIR = Path(sys.argv[2])
import roof_report as rr  # noqa: E402
from vuckfield import roofs  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402

rid, ux, uy = sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
region, dtm, dsm, ways = rr.region_buildings(rid)
by_id = {w.id: w for w in ways}
for wid in map(int, sys.argv[6:]):
    w = by_id[wid]
    around = tuple(rr.SHIFTS.get(rid, {}).get(wid, (0.0, 0.0)))
    pts = footprint_samples(w, inset=0.5)
    got = roofs._local_offset(w, dtm, dsm, around)
    print(f"{wid} {w.tags.get('addr:housenumber')} {w.tags.get('addr:street')} area {w.polygon().area:.0f} "
          f"read {got[0]:+.2f},{got[1]:+.2f}")
    for k in range(0, 7):
        dx, dy = around[0] + k * ux, around[1] + k * uy
        g = dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
        s = dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
        h = s - g
        print(f"   shift {dx:+.1f},{dy:+.1f}: raised {float((h > 2).mean()):.2f}  h p50 {np.percentile(h, 50):.2f} "
              f"p90 {np.percentile(h, 90):.2f}  DSM p95 {np.percentile(s, 95):.2f}  ground {np.median(g):.2f}")
