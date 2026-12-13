"""#100 debug: one building's per-slope crease lines and band clips. usage: dbg1.py <code root> <capture> <way id>"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from vuckfield import meshes, roofs, textures  # noqa: E402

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
for i, segs in cr.items():
    poly, plane = slopes[i]
    g = np.array([plane[1], plane[2]])
    lines = shapely.line_merge(shapely.MultiLineString([[p0, p1] for p0, p1 in segs]), directed=True)
    print("slope", i, poly.geom_type, "valid", poly.is_valid, "area", round(poly.area, 3))
    for line in shapely.get_parts(lines):
        c = np.asarray(line.coords)[:, :2]
        t = np.diff(c, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        nrm = np.column_stack([-t[:, 1], t[:, 0]])
        dd = textures.RIDGE_CAP_M / np.sqrt(1 + (nrm @ g) ** 2)
        o = roofs._mitred(c, nrm, dd)
        print("  line", np.round(c, 3).tolist(), "len", round(line.length, 3))
        for s in range(len(c) - 1):
            quad = Polygon([c[s], c[s + 1], o[s + 1], o[s]])
            v = shapely.make_valid(quad)
            clip = v.intersection(poly)
            print(f"    quad {s}: valid {quad.is_valid} area {quad.area:.4f} clip {clip.geom_type} {clip.area:.4f}"
                  f" o {np.round(o[s], 3).tolist()} {np.round(o[s + 1], 3).tolist()}")
