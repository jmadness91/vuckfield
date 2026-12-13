"""Reviewer #100: every crease main's code has and the change's not, over a captured region's capped buildings, classed
by the slope beside it that the failing probe crossed: a sliver (that slope's 2 area / perimeter under CAP_SIDE_M) or
not (a junction: the probe crossed another crease near the line's end). Runs main's _creases from a copy (imported
by path, as vuckfield.roofs_main) and the change's. usage: python -I lost_all.py <main root> <new root> <capture.pkl>"""
import ctypes
import importlib.util
import pickle
import sys
from collections import Counter
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
main_root, new_root = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(new_root / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import meshes, roofs, textures  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(new_root.resolve())
spec = importlib.util.spec_from_file_location("vuckfield.roofs_main", main_root / "pipeline" / "vuckfield" / "roofs.py")
rm = importlib.util.module_from_spec(spec)
sys.modules["vuckfield.roofs_main"] = rm
spec.loader.exec_module(rm)
assert not hasattr(rm, "CAP_SIDE_M") and hasattr(roofs, "CAP_SIDE_M")
d = pickle.load(open(sys.argv[3], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
choices = kw.get("choices") or {}
seen = kw.get("seen") or {}
O = (region.origin_e, region.origin_n)
cls = Counter()
ex = {}
for way in ways:
    roof = meshes.building_roof(way, surface, fitted)
    material = choices[way.id][0] if way.id in choices else meshes.roof_material(way, roof, seen.get(way.id))
    if textures.ridge_of(material) is None:
        continue
    _, _, faces = roofs._local_roof(way.polygon(), roof, O)
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    new = roofs._creases(slopes)
    old = rm._creases(slopes)
    segs = [shapely.LineString([a, b]) for s in new.values() for a, b in s]
    un = shapely.union_all(segs) if segs else shapely.GeometryCollection()
    done = set()
    for i, s in old.items():
        for a, b in s:
            key = frozenset((tuple(np.round(a, 6)), tuple(np.round(b, 6))))
            if key in done:
                continue  # each crease once
            done.add(key)
            lost = shapely.LineString([a, b]).difference(un.buffer(1e-4))
            if lost.length < 1e-3:
                continue
            L = float(np.hypot(*(b - a)))
            left = np.array([a[1] - b[1], b[0] - a[0]]) / L
            g = lost if lost.geom_type == "LineString" else max(shapely.get_parts(lost), key=lambda q: q.length)
            m = np.asarray(shapely.line_interpolate_point(g, 0.5, normalized=True).coords[0])
            narrow = []
            for sgn in (1.0, -1.0):
                p0 = shapely.Point(m + 1e-4 * sgn * left)
                probe = shapely.LineString([m + 1e-4 * sgn * left, m + roofs.CAP_SIDE_M * sgn * left])
                for sk, _ in slopes:
                    if sk.covers(p0) and not sk.covers(probe):
                        narrow.append(2 * sk.area / sk.length)
            kind = "sliver" if narrow and min(narrow) < roofs.CAP_SIDE_M else "junction/other"
            cls[kind] += lost.length
            ex.setdefault(kind, []).append((way.id, round(lost.length, 3)))
print(region.id, {k: round(v, 2) for k, v in cls.items()},
      {k: sorted(v, key=lambda x: -x[1])[:4] for k, v in ex.items()}, flush=True)
