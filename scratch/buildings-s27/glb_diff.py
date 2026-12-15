"""Which buildings a change redrew: buildings.glb's vertices (by material, rounded to 1 mm) in two builds, the
vertices only one has, and the buildings whose outline (buffered 0.3 m) holds any, by region. Outlines from
tools/roof_report.py's region_buildings in `checkout` (the build's own: warped, redrawn).

usage: python -I glb_diff.py <checkout> <build A regions dir> <build B regions dir> <out.json> region [...]
"""
import json
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tools"))
import roof_report as rr  # noqa: E402

A, B, out = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])


def verts(path):
    scene = trimesh.load(path, force="scene")
    got = {}
    for name, g in scene.geometry.items():
        mat = getattr(getattr(g.visual, "material", None), "name", None) or name
        got.setdefault(mat, []).append(np.round(np.asarray(g.vertices, dtype=np.float64) * 1000).astype(np.int64))
    return {m: np.unique(np.concatenate(v), axis=0) for m, v in got.items()}


def only(a, b):
    """rows of a not in b"""
    if not len(a):
        return a
    if not len(b):
        return a
    av = a.view([("", a.dtype)] * a.shape[1]).ravel()
    bv = b.view([("", b.dtype)] * b.shape[1]).ravel()
    return a[~np.isin(av, bv)]


result = {}
for rid in sys.argv[5:]:
    va, vb = verts(A / rid / "buildings.glb"), verts(B / rid / "buildings.glb")
    changed = []
    for m in set(va) | set(vb):
        x, y = va.get(m, np.empty((0, 3), np.int64)), vb.get(m, np.empty((0, 3), np.int64))
        changed += [only(x, y), only(y, x)]
    pts = np.concatenate(changed) / 1000.0 if changed else np.empty((0, 3))
    region, _, _, ways = rr.region_buildings(rid)
    # glb: x east, y up, z south? read the axes from the manifest-free convention: try both and keep the one that hits
    ids = []
    if len(pts):
        tree_polys = [w.polygon().buffer(0.3) for w in ways]
        tree = shapely.STRtree(tree_polys)
        best = None
        for name, (ex, ny) in {"x,-z": (pts[:, 0], -pts[:, 2]), "x,y": (pts[:, 0], pts[:, 1]),
                               "x,z": (pts[:, 0], pts[:, 2])}.items():
            p = shapely.points(ex + region.origin_e, ny + region.origin_n)
            hit = tree.query(p, predicate="within")
            if best is None or hit.shape[1] > best[1].shape[1]:
                best = (name, hit)
        name, hit = best
        ids = sorted({ways[j].id for j in hit[1]})
        ex, ny = {"x,-z": (pts[:, 0], -pts[:, 2]), "x,y": (pts[:, 0], pts[:, 1]), "x,z": (pts[:, 0], pts[:, 2])}[name]
        P = shapely.points(ex + region.origin_e, ny + region.origin_n)
        tight = shapely.STRtree([w.polygon().buffer(0.05) for w in ways])
        h = tight.query(P, predicate="within")
        owners = np.bincount(h[0], minlength=len(P))  # how many outlines each changed vertex lies on
        own = h[1][owners[h[0]] == 1]
        deep_ids = sorted({ways[j].id for j in own})
        print(f"  with a changed vertex on no other outline: {len(deep_ids)}; only on shared walls: "
              f"{sorted(set(ids) - set(deep_ids))}")
        ids = {"near": ids, "inside": deep_ids}
        print(f"{rid}: {len(pts)} vertices in one build only ({name}: {hit.shape[1]} inside outlines); "
              f"{len(ids)} buildings redrawn")
    else:
        print(f"{rid}: no vertex moved")
    result[rid] = ids
out.write_text(json.dumps(result, indent=1))
