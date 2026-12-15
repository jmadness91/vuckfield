"""The 1 m search's best raised share (near) and the 3 m reach's (far), unrounded, for roofs: those an unguarded run
newly fitted (in after.json, not fitted in before.json), and region/id pairs given.

usage: python -I farval.py <checkout> before.json after.json [region/id ...]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tools"))
import roof_report as rr  # noqa: E402
from vuckfield import roofs  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402

a, b = json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))
want = defaultdict(list)
fitted = lambda d, k: k in d  # noqa: E731
for k in sorted(set(a) | set(b)):
    if fitted(b, k) != fitted(a, k):
        r, wid = k.split("/")
        want[r].append((int(wid), "new" if fitted(b, k) else "lost"))
for spec in sys.argv[4:]:
    r, wid = spec.split("/")
    want[r].append((int(wid), "given"))
for rid, ids in sorted(want.items()):
    region, dtm, dsm, ways = rr.region_buildings(rid)
    shifts = rr.SHIFTS.get(rid, {})
    by_id = {w.id: w for w in ways}
    for wid, why in ids:
        w = by_id[wid]
        around = shifts.get(wid, (0.0, 0.0))
        pts = footprint_samples(w, inset=0.5)
        near = roofs._raised_shares(pts, dtm, dsm, around, roofs.LOCAL_SHIFT_M)[2].max()
        far = roofs._raised_shares(pts, dtm, dsm, around, roofs.REACH_M)[2].max()
        print(f"{rid}/{wid} {why}: near {near:.4f} far {far:.4f} {dict(w.tags).get('addr:street', '')}")
