"""For every roof D183.1 reads elsewhere (reads.json rows with new=True): what it reads there.
- the point cloud's classes under its footprint samples (inset 0.5 m), at main's read (1 m) and at the reach: share
  BUILDING and share HIDDEN (canopy with nothing under it: trees);
- the share of its footprint, moved to where it is read, that overlaps a neighbour's footprint moved to where that is
  read (d4d1ede's _local_offset for both): the same LIDAR read twice; at main's reads (1 m for both) for comparison;
- the same against the neighbours' outlines as drawn.

usage: python -I -B neighbours.py <copy> <cache dir> <reads.json> <out.json> region [...]
"""
import json
import sys
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
sys.path.insert(0, str(copy / "pipeline" / "tools"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely import affinity  # noqa: E402

import vuckfield  # noqa: E402
from vuckfield import region as region_mod  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
region_mod.CACHE_DIR = Path(sys.argv[2])
import roof_report as rr  # noqa: E402
from vuckfield import outlines, roofs  # noqa: E402
from vuckfield.align import footprint_samples  # noqa: E402

reads = json.loads(Path(sys.argv[3]).read_text())
out_path = Path(sys.argv[4])
result = json.loads(out_path.read_text()) if out_path.exists() else {}


def near_of(w, dtm, dsm, around):
    pts = footprint_samples(w, inset=0.5)
    if len(pts) < 6:
        return around
    dxs, dys, s = roofs._raised_shares(pts, dtm, dsm, around, roofs.LOCAL_SHIFT_M)
    pl = s >= s.max() - 0.02
    return float(dxs[pl].mean()), float(dys[pl].mean())


for rid in sys.argv[5:]:
    rows = [r for r in reads[rid]["rows"] if r["new"]]
    if not rows:
        result[rid] = []
        continue
    region, dtm, dsm, ways = rr.region_buildings(rid)
    pc = outlines.load(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
    shifts = rr.SHIFTS.get(rid, {})
    by_id = {w.id: w for w in ways}
    polys = [w.polygon() for w in ways]
    tree = shapely.STRtree(polys)
    cache_new, cache_old = {}, {}

    def read_new(w):
        if w.id not in cache_new:
            cache_new[w.id] = roofs._local_offset(w, dtm, dsm, tuple(shifts.get(w.id, (0.0, 0.0))))
        return cache_new[w.id]

    def read_old(w):
        if w.id not in cache_old:
            cache_old[w.id] = near_of(w, dtm, dsm, tuple(shifts.get(w.id, (0.0, 0.0))))
        return cache_old[w.id]

    out = []
    for r in rows:
        w = by_id[r["id"]]
        poly = w.polygon()
        pts = footprint_samples(w, inset=0.5)
        near, reach = tuple(r["near"]), tuple(r["reach"])
        lab_n = pc.at(pts[:, 0] + near[0], pts[:, 1] + near[1])
        lab_r = pc.at(pts[:, 0] + reach[0], pts[:, 1] + reach[1])
        others = [ways[j] for j in tree.query(poly.buffer(6.0)) if ways[j].id != w.id]
        moved_r = affinity.translate(poly, *reach)
        moved_n = affinity.translate(poly, *near)
        ov_new = ov_old = ov_drawn_r = ov_drawn_n = 0.0
        worst = None
        for o in others:
            op = o.polygon()
            a = moved_r.intersection(affinity.translate(op, *read_new(o))).area / poly.area
            b = moved_n.intersection(affinity.translate(op, *read_old(o))).area / poly.area
            ov_new += a
            ov_old += b
            ov_drawn_r += moved_r.intersection(op).area / poly.area
            ov_drawn_n += moved_n.intersection(op).area / poly.area
            if a > 0.02 and (worst is None or a > worst[1]):
                worst = (o.id, round(a, 3), o.tags.get("building"))
        out.append(dict(id=w.id, building=w.tags.get("building"), name=r["name"], top=r["top"], far=r["far"],
                        near=[round(v, 2) for v in near], reach=[round(v, 2) for v in reach],
                        bld_near=round(float((lab_n == outlines.BUILDING).mean()), 3),
                        bld_reach=round(float((lab_r == outlines.BUILDING).mean()), 3),
                        tree_near=round(float((lab_n == outlines.HIDDEN).mean()), 3),
                        tree_reach=round(float((lab_r == outlines.HIDDEN).mean()), 3),
                        twice_main=round(ov_old, 3), twice_new=round(ov_new, 3), worst=worst,
                        on_drawn_main=round(ov_drawn_n, 3), on_drawn_new=round(ov_drawn_r, 3)))
    result[rid] = out
    out_path.write_text(json.dumps(result, indent=1))
    for o in out:
        flag = []
        if o["bld_reach"] < o["bld_near"] - 0.02:
            flag.append("BUILDING-CLASS FELL")
        if o["tree_reach"] > o["tree_near"] + 0.02:
            flag.append("MORE CANOPY")
        if o["twice_new"] > o["twice_main"] + 0.05:
            flag.append("READS A NEIGHBOUR'S READ")
        print(f"{rid}/{o['id']} [{o['building']}] {o['name']!r} top {o['top']:.2f} far {o['far']:.2f} "
              f"bld {o['bld_near']:.2f}->{o['bld_reach']:.2f} tree {o['tree_near']:.2f}->{o['tree_reach']:.2f} "
              f"twice {o['twice_main']:.2f}->{o['twice_new']:.2f} {o['worst']} drawn {o['on_drawn_main']:.2f}->"
              f"{o['on_drawn_new']:.2f} {' '.join(flag)}", flush=True)
