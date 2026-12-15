"""One building's drawn vertices in two builds' buildings.glb, by material (within its outline + 0.05 m): counts, the
vertices only one build has, and their heights.

usage: python -I one_bld.py <checkout> <A regions> <B regions> <region> <way id>
"""
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tools"))
import roof_report as rr  # noqa: E402

A, B, rid, wid = Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5])
region, _, _, ways = rr.region_buildings(rid)
poly = next(w for w in ways if w.id == wid).polygon().buffer(0.05)
others = [w for w in ways if w.id != wid and w.polygon().distance(poly) < 1.0]
print("neighbours:", [(w.id, w.tags.get("building"), w.tags.get("addr:housenumber")) for w in others])


def mine(path):
    scene = trimesh.load(path, force="scene")
    got = {}
    for name, g in scene.geometry.items():
        v = np.asarray(g.vertices, dtype=np.float64)
        inside = shapely.contains_xy(poly, v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n)
        mat = getattr(getattr(g.visual, "material", None), "name", None) or name
        if inside.any():
            got.setdefault(mat, set()).update(map(tuple, np.round(v[inside] * 1000).astype(int)))
    return got


a, b = mine(A / rid / "buildings.glb"), mine(B / rid / "buildings.glb")
for m in sorted(set(a) | set(b)):
    x, y = a.get(m, set()), b.get(m, set())
    oa, ob = x - y, y - x
    print(f"{m}: {len(x)} -> {len(y)}; only before {len(oa)}, only after {len(ob)}",
          f"| heights before {sorted({p[1] / 1000 for p in oa})[:6]} after {sorted({p[1] / 1000 for p in ob})[:6]}"
          if oa or ob else "")
