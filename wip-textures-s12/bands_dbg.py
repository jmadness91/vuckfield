"""Reviewer #100: replicate _caps' line and band steps (the change's code) for one building's slopes, printing each
slope's merged lines (capped or not), its band pieces and their overlap with one another.
usage: python -I bands_dbg.py <code root> new.pkl wid [slope ...]"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from vuckfield import roofs, textures  # noqa: E402

d = pickle.load(open(sys.argv[2], "rb"))[int(sys.argv[3])]
want = {int(x) for x in sys.argv[4:]}
slopes = d["slopes"]
creases = roofs._creases(slopes)
lines_of, long_ = {}, set()
for i, segs in creases.items():
    lines = shapely.line_merge(shapely.MultiLineString([[p0, p1] for p0, p1 in segs]), directed=True)
    lines_of[i] = [np.asarray(line.coords)[:, :2] for line in shapely.get_parts(lines)]
    for c in lines_of[i]:
        if np.linalg.norm(np.diff(c, axis=0), axis=1).sum() >= roofs.CAP_MIN_LINE_M:
            long_ |= {frozenset((roofs._key(a), roofs._key(b))) for a, b in zip(c[:-1], c[1:])}
for i in sorted(creases):
    if want and i not in want:
        continue
    poly, plane = slopes[i]
    g = np.array([plane[1], plane[2]])
    print(f"slope {i}: {len(creases[i])} crease segments, {len(lines_of[i])} lines")
    quads = []
    for c in lines_of[i]:
        L = np.linalg.norm(np.diff(c, axis=0), axis=1)
        capped = any(frozenset((roofs._key(a), roofs._key(b))) in long_ for a, b in zip(c[:-1], c[1:]))
        print(f"   line {len(c)} pts, {L.sum():.3f} m, capped {capped}: {np.round(c[0], 3).tolist()} ..."
              f" {np.round(c[-1], 3).tolist()} seg lengths {np.round(L, 4).tolist()[:8]}")
        if not capped:
            continue
        t = np.diff(c, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        nrm = np.column_stack([-t[:, 1], t[:, 0]])
        dd = textures.RIDGE_CAP_M / np.sqrt(1 + (nrm @ g) ** 2)
        o = roofs._mitred(c, nrm, dd)
        for s in range(len(c) - 1):
            q = shapely.make_valid(Polygon([c[s], c[s + 1], o[s + 1], o[s]]))
            quads.append((q, s, len(quads)))
            print(f"      quad seg {s} area {q.area:.4f} in slope {q.intersection(poly).area:.4f}")
    for a in range(len(quads)):
        for b in range(a + 1, len(quads)):
            ov = quads[a][0].intersection(quads[b][0]).area
            if ov > 1e-4:
                print(f"   quads {a} and {b} overlap {ov:.4f} m^2 (before the placed cut)")
