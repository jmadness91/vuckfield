"""Which buildings two builds draw differently: every triangle of buildings.glb (and landmark_*.glb), by material, given
to the nearest outline (within 1 m of its centroid; the build's outlines from the copy's tools/roof_report), compared
as sets of triangles (vertices rounded to 1 mm). Per changed building: the materials whose triangles changed, the
roof top (highest vertex over the outline) before and after, and the triangle count per material kind.

usage: python -I -B glbcmp.py <copy> <cache dir> <A regions dir> <B regions dir> <out.json> region [...]
"""
import json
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

A, B, out_path = Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5])


def triangles(folder: Path):
    """{material: (tris (n, 3, 3) in mm ints, local x east / y up / z south)} over buildings.glb and landmarks."""
    got = defaultdict(list)
    for f in [folder / "buildings.glb", *sorted(folder.glob("landmark_*.glb"))]:
        scene = trimesh.load(f, force="scene")
        for node in scene.graph.nodes_geometry:
            tf, gname = scene.graph[node]
            g = scene.geometry[gname]
            v = trimesh.transform_points(np.asarray(g.vertices, dtype=np.float64), tf)
            mat = getattr(getattr(g.visual, "material", None), "name", None) or gname
            tri = np.round(v[np.asarray(g.faces)] * 1000).astype(np.int64)
            got[f"{f.stem}:{mat}" if f.stem != "buildings" else mat].append(tri)
    return {m: np.concatenate(t) for m, t in got.items()}


result = json.loads(out_path.read_text()) if out_path.exists() else {}
for rid in sys.argv[6:]:
    region, _, _, ways = rr.region_buildings(rid)
    ox, oy = region.origin_e, region.origin_n
    polys = [w.polygon() for w in ways]
    tree = shapely.STRtree(polys)
    per = {}
    for side, folder in (("a", A / rid), ("b", B / rid)):
        tris = triangles(folder)
        for mat, t in tris.items():
            c = t.mean(axis=1) / 1000.0
            pts = shapely.points(c[:, 0] + ox, -c[:, 2] + oy)
            idx, dist = tree.query_nearest(pts, max_distance=1.0, return_distance=True, all_matches=False)
            owner = np.full(len(t), -1)
            owner[idx[0]] = idx[1]
            # sort each triangle's vertices so that winding/order does not count, then rows as keys
            tv = np.ascontiguousarray(t).view([("x", np.int64), ("y", np.int64), ("z", np.int64)]).reshape(len(t), 3)
            key = np.ascontiguousarray(np.sort(tv, axis=1)).view(np.uint8).reshape(len(t), 72)
            for k in np.unique(owner):
                m = owner == k
                d = per.setdefault(int(k), {}).setdefault(mat, {"a": None, "b": None, "ya": None, "yb": None})
                d[side] = set(map(bytes, key[m]))
                d["y" + side] = float(t[m][:, :, 1].max()) / 1000.0
    changed = {}
    for k, mats in per.items():
        diff = {m: (len(v["a"] or ()), len(v["b"] or ())) for m, v in mats.items() if (v["a"] or set()) != (v["b"] or set())}
        if not diff:
            continue
        wid = ways[k].id if k >= 0 else -1
        ya = max((v["ya"] for v in mats.values() if v["ya"] is not None), default=None)
        yb = max((v["yb"] for v in mats.values() if v["yb"] is not None), default=None)
        changed[str(wid)] = dict(
            building=ways[k].tags.get("building") if k >= 0 else None,
            name=(ways[k].tags.get("name") or ways[k].tags.get("addr:housename") or " ".join(filter(None, (
                ways[k].tags.get("addr:housenumber"), ways[k].tags.get("addr:street"))))) if k >= 0 else None,
            top=(ya, yb), materials=diff,
            mats_a=sorted(m for m, v in mats.items() if v["a"]), mats_b=sorted(m for m, v in mats.items() if v["b"]))
    result[rid] = changed
    out_path.write_text(json.dumps(result, indent=1))
    print(f"{rid}: {len(changed)} buildings drawn differently: {sorted(changed)}", flush=True)
