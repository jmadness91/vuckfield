"""#100: each crease segment of one building, with the roof's drop CAP_SIDE_M out on each side at 1/4, 1/2, 3/4.
usage: python -I sides.py <code root> <capture.pkl> <way id>"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
O = (region.origin_e, region.origin_n)
way = next(w for w in ways if w.id == int(sys.argv[3]))
roof = meshes.building_roof(way, surface, fitted)
_, _, faces = roofs._local_roof(way.polygon(), roof, O)
slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [k for _, _, k in faces])
cr = roofs._creases(slopes)
done = set()
for i, segs in cr.items():
    for p0, p1 in segs:
        key = frozenset((roofs._key(p0), roofs._key(p1)))
        if key in done:
            continue
        done.add(key)
        L = float(np.hypot(*(p1 - p0)))
        t = (p1 - p0) / L
        left = np.array([-t[1], t[0]])
        drops = []
        for f in (0.25, 0.5, 0.75):
            m = p0 + f * (p1 - p0)
            z = float(roofs._plane_z(slopes[i][1], m))
            dl = float(roofs._beside(slopes, (m + roofs.CAP_SIDE_M * left)[None], slopes[i][1])[0]) - z
            dr = float(roofs._beside(slopes, (m - roofs.CAP_SIDE_M * left)[None], slopes[i][1])[0]) - z
            drops.append((round(dl * 1000, 1), round(dr * 1000, 1)))
        print(f"slope {i}: {np.round(p0 + O, 2).tolist()} -> {np.round(p1 + O, 2).tolist()} {L:.2f} m, drops mm {drops}")
