"""Reviewer #100: for each crease main has and the change not, which slopes, where on the outline, and what the side
probes read. usage: python -I why_lost.py <new code root> main.pkl new.pkl"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import roofs  # noqa: E402

A, B = pickle.load(open(sys.argv[2], "rb")), pickle.load(open(sys.argv[3], "rb"))
for wid in A:
    slopes = B[wid]["slopes"]
    outline = shapely.union_all([s for s, _ in slopes])
    segsB = [shapely.LineString([a, b]) for s in B[wid]["creases"].values() for a, b in s]
    ub = shapely.union_all(segsB) if segsB else shapely.GeometryCollection()
    print("==", wid, "slopes", len(slopes), "outline bounds", np.round(outline.bounds, 2).tolist())
    for i, s in A[wid]["creases"].items():
        for a, b in s:
            seg = shapely.LineString([a, b])
            lost = seg.difference(ub.buffer(1e-4))
            if lost.length < 1e-3:
                continue
            # the other slope
            js = [j for j, sj in A[wid]["creases"].items() if j != i and any(
                np.allclose(a2, b) and np.allclose(b2, a) for a2, b2 in sj)]
            j = js[0] if js else None
            if j is None or i > j:
                continue
            pi, pj = slopes[i][1], slopes[j][1]
            L = float(np.hypot(*(b - a)))
            left = np.array([a[1] - b[1], b[0] - a[0]]) / L
            print(f"  seg {i}-{j} len {L:.3f} lost {lost.length:.3f}  a {np.round(a, 3).tolist()} b {np.round(b, 3).tolist()}"
                  f"  ends on outline: {outline.boundary.distance(shapely.Point(a)):.3f} {outline.boundary.distance(shapely.Point(b)):.3f}"
                  f"  g_i {np.round(pi[1:], 3).tolist()} g_j {np.round(pj[1:], 3).tolist()}")
            k = max(1, int(np.ceil(L / roofs.CAP_STEP_M)))
            cut = np.linspace(0, 1, k + 1)
            mids = a + ((cut[:-1] + cut[1:]) / 2)[:, None] * (b - a)
            z = roofs._plane_z(pi, mids)
            zl = roofs._beside(slopes, mids + roofs.CAP_SIDE_M * left, pi) - z
            zr = roofs._beside(slopes, mids - roofs.CAP_SIDE_M * left, pj) - z
            covl = [[q for q, (sq, _) in enumerate(slopes) if sq.covers(shapely.Point(m))] for m in mids + roofs.CAP_SIDE_M * left]
            covr = [[q for q, (sq, _) in enumerate(slopes) if sq.covers(shapely.Point(m))] for m in mids - roofs.CAP_SIDE_M * left]
            for t in range(k):
                print(f"     step {t}: dz left {zl[t]:+.4f} {covl[t]}  right {zr[t]:+.4f} {covr[t]}")
