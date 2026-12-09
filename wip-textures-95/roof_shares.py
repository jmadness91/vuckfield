"""Roof coverings by building kind, and roof geometry a covering must handle: area by pitch, ridge / hip / valley
length (convex and concave creases between two pitched faces), from captured building_meshes inputs.
usage: python -I roof_shares.py <cap dir> <out json> [regions...]"""
import json
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon

from vuckfield import meshes, roofs

cap, out = Path(sys.argv[1]), Path(sys.argv[2])
regions = sys.argv[3:] or sorted(p.stem for p in cap.glob("*.pkl"))


def kind_of(w, shops):
    t = w.tags
    if not meshes.has_windows(w):
        return "outbuilding"  # garage, shed, industrial ...
    if meshes.is_shop(w, shops) or any(k in t for k in meshes.COMMERCIAL):
        return "shop/business"
    if meshes._house_kind(w, shops):
        return "house"
    return "other"  # flats, schools, churches, named building=yes ...


def faces_of(w, roof, ox, oy):
    local = Polygon([(x - ox, y - oy) for x, y in w.polygon().exterior.coords],
                    [[(x - ox, y - oy) for x, y in r.coords] for r in w.polygon().interiors]).buffer(0)
    raw = local
    local = shapely.set_precision(local, roofs.GRID_M)
    if roof.wings:
        wings = [roofs.Wing(x.frame.shifted(-ox, -oy), x.shape, x.eave, x.rise) for x in roof.wings]
    else:
        wings = [roofs.Wing(roofs.Frame.of(local), roof.shape, roof.eave, roof.rise)]
    return roofs._roof_faces(local if len(wings) == 1 else raw, wings, roof.ground), wings


def key(p):
    return (round(float(p[0]), 3), round(float(p[1]), 3))


res = {"by_kind": defaultdict(lambda: defaultdict(float)), "area_by_kind": defaultdict(lambda: defaultdict(float)),
       "pitch_area": defaultdict(lambda: defaultdict(float)), "crease_m": defaultdict(lambda: defaultdict(float)),
       "buildings": 0}
PITCH_BINS = (0, 5, 10, 12, 15, 20, 25, 30, 35, 40, 45, 50, 90)
for reg in regions:
    d = pickle.load(open(cap / f"{reg}.pkl", "rb"))
    ways, region, surface, fitted = d["args"][:4]
    kw = d["kwargs"]
    shops, choices, seen = kw.get("shops") or frozenset(), kw.get("choices") or {}, kw.get("seen") or {}
    ox, oy = region.origin_e, region.origin_n
    for w in ways:
        roof = meshes.building_roof(w, surface, fitted)
        cover = choices[w.id][0] if w.id in choices else meshes.roof_material(w, roof, seen.get(w.id))
        k = kind_of(w, shops)
        res["by_kind"][k][cover] += 1
        res["buildings"] += 1
        try:
            faces, wings = faces_of(w, roof, ox, oy)
        except Exception as e:  # noqa: BLE001
            print("faces failed", reg, w.id, e)
            continue
        edges = {}
        info = []
        for i, (f, plane, wk) in enumerate(faces):
            g = math.hypot(plane[1], plane[2])
            pitch = math.degrees(math.atan(g))
            area = f.area * math.sqrt(1 + g * g)
            mat = "roof_felt" if g < 1e-9 else cover
            res["area_by_kind"][k][mat] += area
            b = np.searchsorted(PITCH_BINS, pitch, side="right") - 1
            res["pitch_area"][mat][f"{PITCH_BINS[b]}-{PITCH_BINS[b + 1]}"] += area
            info.append((f, plane, g))
            for ring in [f.exterior, *f.interiors]:
                c = np.asarray(ring.coords)
                for p0, p1 in zip(c[:-1], c[1:]):
                    edges[(key(p0), key(p1))] = (i, p0, p1)
        done = set()
        for (a, b), (i, p0, p1) in edges.items():
            j = edges.get((b, a))
            if j is None or (b, a) in done:
                continue
            done.add((a, b))
            j = j[0]
            (fa, pa, ga), (fb, pb, gb) = info[i], info[j]
            if ga < math.tan(math.radians(5)) or gb < math.tan(math.radians(5)):
                continue
            mid = (p0 + p1) / 2
            za = pa[0] + pa[1:] @ mid
            zb = pb[0] + pb[1:] @ mid
            if abs(za - zb) > 0.01:
                continue  # a step, not a crease
            ia = np.asarray(fa.representative_point().coords[0])
            ib = np.asarray(fb.representative_point().coords[0])
            # convex: each face below the other's plane extended over it
            ca = (pb[0] + pb[1:] @ ia) - (pa[0] + pa[1:] @ ia)
            cb = (pa[0] + pa[1:] @ ib) - (pb[0] + pb[1:] @ ib)
            length = float(np.hypot(*(p1 - p0)))
            if abs(ca) < 0.02 and abs(cb) < 0.02:
                kindc = "coplanar"
            elif ca > 0 and cb > 0:
                kindc = "ridge" if abs(p1[0] - p0[0]) * 0 + abs(float(pa[1:] @ (p1 - p0))) < 0.01 * length else "hip"
            elif ca < 0 and cb < 0:
                kindc = "valley"
            else:
                kindc = "mixed"
            res["crease_m"][cover][kindc] += length
    print(reg, "done", flush=True)


def plain(x):
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items()}
    return round(x, 1) if isinstance(x, float) else x


out.write_text(json.dumps(plain(res), indent=1))
print(json.dumps(plain(res), indent=1))
