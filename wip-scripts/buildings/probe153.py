"""#153's storeys as drawn: for each building, the storey height and rows of its final drawing, against the same floor
counted without the lift (main before D153.1), each wing's eaves over its storeys' start, its weight and rows, and
the blank band between the main wing's top lintel and its eaves; for each building the lift changed, its facade walls
(grouped by plane) whose rows of windows or storey differ, with where they are and which way they face.

usage: python -I probe153.py <checkout> <capture.pkl> <out.json> [way ids ...]
With way ids: only those (and their neighbours within 60 m, so doors and floors are found as in the build).
"""
import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np

checkout, cap, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ids = {int(a) for a in sys.argv[4:]}
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes, roofs, textures  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
import shapely  # noqa: E402

args, kwargs = pickle.load(open(cap, "rb"))
ways = args[0]
region = args[1]
ox, oy = region.origin_e, region.origin_n
if ids:
    targets = [w for w in ways if w.id in ids]
    zone = shapely.union_all([w.polygon().buffer(60) for w in targets])
    ways = [w for w in ways if w.polygon().intersects(zone)]
    args = (ways, *args[1:])

LINTEL = textures.WINDOW_REACH["y"][1] / textures.STOREY_M
last = {}
real_bs = roofs._building_storey


def bs(wings, lift=0.0):
    h = real_bs(wings, lift)
    last["wings"], last["lift"], last["storey"] = list(wings), lift, h
    return h


roofs._building_storey = bs
real_bpg = roofs.building_part_groups
current = {}
result = {}


class G(dict):
    info = None

    def __getitem__(self, k):
        if k == "plain" and self.info is not None:
            result[current["id"]] = self.info
        return dict.__getitem__(self, k)


def bpg(footprint, roof, base, origin, floor_z=None, facade=False, **kw):
    last.clear()
    g = G(real_bpg(footprint, roof, base, origin, floor_z=floor_z, facade=facade, **kw))
    if last:
        g.info = {"floor": floor_z, "count_from": kw.get("count_from"), **dict(last),
                  "call": (footprint, roof, base, origin, floor_z, facade, kw), "facade": g["facade"]}
    return g


roofs.building_part_groups = bpg
real_roof = meshes.building_roof


def roof_of(way, *a, **k):
    current["id"] = way.id
    return real_roof(way, *a, **k)


meshes.building_roof = roof_of
meshes.building_meshes(*args, **kwargs)
roofs.building_part_groups = real_bpg
roofs._building_storey = real_bs


def walls(part):
    """Facade walls by plane: [(mid BNG e, n, z), outward bearing (deg), width m, v max (storeys), rows]."""
    if not len(part.faces):
        return []
    v = part.verts
    groups = {}
    for f, t in enumerate(part.faces):
        a, b, c = v[t]
        nrm = np.cross(b - a, c - a)
        if np.hypot(*nrm[:2]) < 1e-9:
            continue
        nh = nrm[:2] / np.hypot(*nrm[:2])
        d = float(nh @ a[:2])
        key = (round(math.degrees(math.atan2(nh[0], nh[1])) % 360), round(d, 1))
        groups.setdefault(key, []).append(f)
    outw = []
    for (bearing, _), fs in groups.items():
        idx = np.unique(part.faces[fs].ravel())
        p = v[idx]
        vmax = float(part.uv[idx, 1].max())
        rows = max(0, math.floor(vmax - LINTEL + 1e-6) + 1)
        width = float(np.ptp(p[:, 0]) ** 2 + np.ptp(p[:, 1]) ** 2) ** 0.5
        outw.append(((round(float(p[:, 0].mean()) + ox, 1), round(float(p[:, 1].mean()) + oy, 1),
                      round(float(p[:, 2].min()), 2), round(float(p[:, 2].max()), 2)),
                     bearing, round(width, 1), round(vmax, 2), rows))
    return sorted(outw, key=lambda w: -w[2])


rows = []
for w in ways:
    if ids and w.id not in ids:
        continue
    info = result.get(w.id)
    if info is None:
        continue
    wings, lift, h = info["wings"], info["lift"], info["storey"]
    h0 = real_bs(wings, 0.0)
    main = max(range(len(wings)), key=lambda i: wings[i][1])
    e_main = wings[main][0]

    def band(h_):
        n = roofs._storeys(e_main, h_)
        return n, e_main - (h_ * (n - 1) + LINTEL * h_)
    c = w.polygon().centroid
    row = {
        "id": w.id, "name": " ".join(filter(None, [w.tags.get("addr:housenumber"), w.tags.get("addr:street"),
                                                   w.tags.get("name")])),
        "e": round(c.x, 1), "n": round(c.y, 1), "floor": round(info["floor"], 3),
        "lift": round(lift, 3), "storey": round(h, 3), "storey_main": round(h0, 3),
        "wings": [(round(e, 2), round(a, 1), roofs._storeys(e, h0), roofs._storeys(e, h)) for e, a in wings],
        "main_eave": round(e_main, 2), "main_rows_band": [band(h0)[0], round(band(h0)[1], 2), band(h)[0],
                                                          round(band(h)[1], 2)],
    }
    if abs(h - h0) > 1e-9 or (ids and w.id in ids):
        fp, roof, base, origin, floor_z, facade, kw = info["call"]
        before = real_bpg(fp, roof, base, origin, floor_z=floor_z, facade=facade, **{**kw, "count_from": None})
        wa, wb = walls(info["facade"]), walls(before["facade"])
        row["walls_after"], row["walls_before"] = wa, wb
    rows.append(row)
json.dump(rows, open(out, "w"), indent=1)
changed = [r for r in rows if abs(r["storey"] - r["storey_main"]) > 1e-6]
print(f"{len(rows)} buildings with facades; {len(changed)} whose storey the lift changed")
for r in rows:
    if r not in changed and not (ids and r["id"] in ids):
        continue
    print(f"\n{r['id']} {r['name']} ({r['e']}, {r['n']}) lift {r['lift']} storey {r['storey_main']} -> {r['storey']}"
          f" main eave {r['main_eave']} rows/band {r['main_rows_band']}")
    print("  wings (eave over start, area, rows before, rows after):", r["wings"])
    for tag in ("walls_before", "walls_after"):
        for wl in r.get(tag, [])[:8]:
            print(f"  {tag[6:]:6s} mid {wl[0]} faces {wl[1]:3d} deg, {wl[2]:5.1f} m wide, v max {wl[3]}, rows {wl[4]}")
