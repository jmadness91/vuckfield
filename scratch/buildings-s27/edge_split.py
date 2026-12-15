"""For every roof two roof_report fits differ on: where D183.1 reads it, whether the reach's plateau touches the
reach's own edge (the building may stand further off still), its near cover, and its rms and shape before and after.
Then rms better / worse split by that flag.

usage: python -I edge_split.py <checkout> before.json after.json
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tools"))
import roof_report as rr  # noqa: E402
from vuckfield import roofs, sources  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

a, b = json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))
changed = defaultdict(list)
for k in set(a) & set(b):
    if a[k] != b[k]:
        r, wid = k.split("/")
        changed[r].append(int(wid))
tally = defaultdict(lambda: [0, 0, 0])
for rid, ids in sorted(changed.items()):
    region, dtm, dsm, ways = rr.region_buildings(rid)
    shifts = rr.SHIFTS.get(rid, {})
    by_id = {w.id: w for w in ways}
    for wid in sorted(ids):
        w = by_id[wid]
        around = shifts.get(wid, (0.0, 0.0))
        pts = footprint_samples(w, inset=0.5)
        dxs, dys, s = roofs._raised_shares(pts, dtm, dsm, around, roofs.LOCAL_SHIFT_M)
        near = s.max()
        X, Y, S = roofs._raised_shares(pts, dtm, dsm, around, roofs.REACH_M)
        pl = S >= S.max() - 0.02
        edge = np.maximum(np.abs(X - around[0]), np.abs(Y - around[1])) >= roofs.REACH_M - 1e-9
        pinned = bool((pl & edge).any())
        at = roofs._local_offset(w, dtm, dsm, around)
        x, y = a[f"{rid}/{wid}"], b[f"{rid}/{wid}"]
        d = (y.get("rms") or 0) - (x.get("rms") or 0)
        k = 0 if d < -0.05 else 1 if d > 0.05 else 2
        tally[pinned][k] += 1
        print(f"{rid}/{wid} near {near:.2f} far {S.max():.2f} read ({at[0]:+.2f},{at[1]:+.2f}) "
              f"{'PINNED' if pinned else 'found '} rms {x.get('rms', 0):.2f} -> {y.get('rms', 0):.2f} "
              f"{x.get('shape')}/{x.get('wings')} -> {y.get('shape')}/{y.get('wings')}")
for p, (better, worse, same) in tally.items():
    print(f"reach {'pinned at its edge' if p else 'found inside'}: rms better {better}, worse {worse}, within 0.05 {same}")
