"""One building's triangles (centroid within its outline + `buf` m) by material in two builds: count, area, height
range (AOD), and for roof materials the area by slope (flat under 5 degrees).

usage: python -I -B one_rv.py <copy> <cache dir> <A regions> <B regions> <region> <buf> <way id> [...]
"""
import sys
from collections import defaultdict
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
sys.path.insert(0, str(copy / "pipeline" / "tools"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
import trimesh  # noqa: E402

import vuckfield  # noqa: E402
from vuckfield import region as region_mod  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
region_mod.CACHE_DIR = Path(sys.argv[2])
import roof_report as rr  # noqa: E402

A, B, rid, buf = Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5], float(sys.argv[6])
region, _, _, ways = rr.region_buildings(rid)
by_id = {w.id: w for w in ways}


def tris(path):
    scene = trimesh.load(path, force="scene")
    out = {}
    for node in scene.graph.nodes_geometry:
        tf, gname = scene.graph[node]
        g = scene.geometry[gname]
        mat = getattr(getattr(g.visual, "material", None), "name", None) or gname
        v = trimesh.transform_points(np.asarray(g.vertices, dtype=np.float64), tf)
        out.setdefault(mat, []).append(v[np.asarray(g.faces)])
    return {m: np.concatenate(t) for m, t in out.items()}


ta, tb = tris(A / rid / "buildings.glb"), tris(B / rid / "buildings.glb")
for wid in map(int, sys.argv[7:]):
    w = by_id[wid]
    poly = w.polygon().buffer(buf)
    print(f"== {rid} {wid} {w.tags.get('name') or w.tags.get('addr:housenumber')} {w.tags.get('addr:street', '')}")
    rows = defaultdict(dict)
    for side, T in (("before", ta), ("after", tb)):
        for m, t in T.items():
            c = t.mean(axis=1)
            inside = shapely.contains_xy(poly, c[:, 0] + region.origin_e, -c[:, 2] + region.origin_n)
            if not inside.any():
                continue
            s = t[inside]
            nrm = np.cross(s[:, 1] - s[:, 0], s[:, 2] - s[:, 0])
            area = np.linalg.norm(nrm, axis=1) / 2
            slope = np.degrees(np.arccos(np.clip(np.abs(nrm[:, 1]) / np.maximum(np.linalg.norm(nrm, axis=1), 1e-12), 0, 1)))
            rows[m][side] = (int(inside.sum()), float(area.sum()), float(s[:, :, 1].min()), float(s[:, :, 1].max()),
                             float(area[slope < 5].sum()))
    for m in sorted(rows):
        a, b = rows[m].get("before"), rows[m].get("after")
        fmt = lambda x: "-" if x is None else f"{x[0]} tris {x[1]:.1f} m2 z {x[2]:.2f}..{x[3]:.2f} flat {x[4]:.1f} m2"  # noqa: E731
        if a != b:
            print(f"  {m}: {fmt(a)}  ->  {fmt(b)}")
