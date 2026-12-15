"""Shopfront and door triangles per building, two builds: each vertical triangle of an M_shopfront_* or M_door_*
material is given to the outline holding a point 0.3 m behind it (against its normal; then in front of it). Prints
every building whose counts differ, with the shop/door area before and after.

usage: python -I -B fronts.py <copy> <cache dir> <A regions> <B regions> region [...]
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

A, B = Path(sys.argv[3]), Path(sys.argv[4])


def fronts(path, ways, tree, ox, oy):
    scene = trimesh.load(path, force="scene")
    got = defaultdict(lambda: defaultdict(float))
    for node in scene.graph.nodes_geometry:
        tf, gname = scene.graph[node]
        g = scene.geometry[gname]
        mat = getattr(getattr(g.visual, "material", None), "name", None) or gname
        kind = "shop" if mat.startswith("M_shopfront") else "door" if mat.startswith("M_door") else None
        if kind is None:
            continue
        v = trimesh.transform_points(np.asarray(g.vertices, dtype=np.float64), tf)
        t = v[np.asarray(g.faces)]
        c = t.mean(axis=1)
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        area = np.linalg.norm(nrm, axis=1) / 2
        nh = nrm[:, [0, 2]] / np.maximum(np.linalg.norm(nrm[:, [0, 2]], axis=1, keepdims=True), 1e-12)
        for sgn in (-1.0, 1.0):
            pe = c[:, 0] + sgn * 0.3 * nh[:, 0] + ox
            pn = -(c[:, 2] + sgn * 0.3 * nh[:, 1]) + oy
            hit = tree.query(shapely.points(pe, pn), predicate="within")
            owner = np.full(len(t), -1)
            owner[hit[0]] = hit[1]
            if sgn < 0:
                first = owner
            else:
                owner = np.where(first >= 0, first, owner)
        for k, a in zip(owner, area):
            got[int(k)][kind] += float(a)
    return got


for rid in sys.argv[5:]:
    region, _, _, ways = rr.region_buildings(rid)
    tree = shapely.STRtree([w.polygon() for w in ways])
    fa = fronts(A / rid / "buildings.glb", ways, tree, region.origin_e, region.origin_n)
    fb = fronts(B / rid / "buildings.glb", ways, tree, region.origin_e, region.origin_n)
    print(f"== {rid}")
    for k in sorted(set(fa) | set(fb)):
        a, b = fa.get(k, {}), fb.get(k, {})
        if any(abs(a.get(x, 0.0) - b.get(x, 0.0)) > 0.01 for x in ("shop", "door")):
            w = ways[k] if k >= 0 else None
            name = (w.tags.get("name") or w.tags.get("shop") or "") if w else ""
            print(f"  {w.id if w else -1} [{w.tags.get('building') if w else ''}] {name!r}: shopfront m2 "
                  f"{a.get('shop', 0):.1f} -> {b.get('shop', 0):.1f}, door m2 {a.get('door', 0):.1f} -> {b.get('door', 0):.1f}")
