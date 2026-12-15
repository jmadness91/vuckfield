"""Where D183.1 reads every building's LIDAR, against main's 1 m search, over every outline of the given regions (as
the build sees them: tools/roof_report.region_buildings of the copy). For each outline whose 1 m search qualifies for
the reach (REACH_FROM <= best < REACH_COVER, plateau on its edge): its best within 1 m and 3 m, both read points, and
whether d4d1ede (with the cover guard) and 8e192e5 (without it) take the reach. Checks d4d1ede's own _local_offset
agrees.

usage: python -I -B reads.py <copy> <cache dir> <out.json> region [...]
"""
import json
import sys
import time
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

out_path = Path(sys.argv[3])
result = json.loads(out_path.read_text()) if out_path.exists() else {}
for rid in sys.argv[4:]:
    t0 = time.time()
    region, dtm, dsm, ways = rr.region_buildings(rid)
    shifts = rr.SHIFTS.get(rid, {})
    rows, n_all, mismatch = [], 0, []
    for w in ways:
        around = tuple(float(v) for v in shifts.get(w.id, (0.0, 0.0)))
        pts = footprint_samples(w, inset=0.5)
        if len(pts) < 6:
            continue
        n_all += 1
        dxs, dys, s = roofs._raised_shares(pts, dtm, dsm, around, roofs.LOCAL_SHIFT_M)
        top = float(s.max())
        pl = s >= top - 0.02
        near = (float(dxs[pl].mean()), float(dys[pl].mean()))
        edge = np.maximum(np.abs(dxs - around[0]), np.abs(dys - around[1])) >= roofs.LOCAL_SHIFT_M - 1e-9
        on_edge = bool((pl & edge).any())
        if not (on_edge and top < roofs.REACH_COVER):
            continue
        X, Y, S = roofs._raised_shares(pts, dtm, dsm, around, roofs.REACH_M)
        far = float(S.max())
        P = S >= far - 0.02
        reach = (float(X[P].mean()), float(Y[P].mean()))
        pinned = bool((P & (np.maximum(np.abs(X - around[0]), np.abs(Y - around[1])) >= roofs.REACH_M - 1e-9)).any())
        gain = far >= top + roofs.REACH_GAIN
        new = top >= roofs.REACH_FROM and gain and far >= roofs.REACH_COVER
        v8e = top >= roofs.REACH_FROM and gain
        got = roofs._local_offset(w, dtm, dsm, around)
        want = reach if new else near
        if abs(got[0] - want[0]) > 1e-9 or abs(got[1] - want[1]) > 1e-9:
            mismatch.append(w.id)
        rows.append(dict(id=w.id, building=w.tags.get("building"), name=w.tags.get("name") or w.tags.get(
            "addr:housename") or " ".join(filter(None, (w.tags.get("addr:housenumber"), w.tags.get("addr:street")))),
            area=round(w.polygon().area, 1), around=around, top=round(top, 4), far=round(far, 4), near=near,
            reach=reach, pinned=pinned, new=new, v8e=v8e, unseen=w.id in rr.UNSEEN.get(rid, ()),
            replaced=w.id in rr.REPLACED.get(rid, ())))
    result[rid] = dict(outlines=n_all, qualify=len(rows), new=sum(r["new"] for r in rows),
                       v8e=sum(r["v8e"] for r in rows), mismatch=mismatch, rows=rows)
    out_path.write_text(json.dumps(result, indent=1))
    print(f"{rid}: {n_all} outlines, {len(rows)} on the edge under cover, d4d1ede reaches {result[rid]['new']}, "
          f"8e192e5 {result[rid]['v8e']}, own _local_offset mismatches {len(mismatch)} ({time.time() - t0:.0f} s)",
          flush=True)
