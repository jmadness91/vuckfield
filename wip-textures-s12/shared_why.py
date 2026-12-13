"""Reviewer #100: for houses whose shared roof the change accepts and main refused, their crease length alone and
shared through a code root, the roofs' shapes, the creases the shared roof adds (plan), and the LIDAR fit.
usage: python -I shared_why.py <code root> <capsh capture.pkl> <new result.pkl> id [id ...]"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import roofs  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
ways, fitted, dtm, dsm = d["args"][:4]
shifts = d["args"][4] if len(d["args"]) > 4 else d["kwargs"].get("shifts") or {}
got = pickle.load(open(sys.argv[3], "rb"))["roofs"]
by_id = {w.id: w for w in ways}


def creases(poly, roof):
    x0, y0 = poly.exterior.coords[0]
    _, _, faces = roofs._local_roof(poly, roof, (float(round(x0)), float(round(y0))))
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    segs = [shapely.LineString([a, b]) for s in roofs._creases(slopes).values() for a, b in s]
    return shapely.union_all(segs) if segs else shapely.GeometryCollection(), slopes


for wid in (int(x) for x in sys.argv[4:]):
    poly = by_id[wid].polygon()
    a, b = fitted[wid], got[wid]
    ca, _ = creases(poly, a)
    cb, sb = creases(poly, b)
    added = cb.difference(ca.buffer(0.05))
    pts, h = roofs.roof_samples(by_id[wid], dtm, dsm, shifts.get(wid, (0.0, 0.0)))[:2]
    print(wid, "shape", a.shape, "->", b.shape, "wings", len(a.wings), "->", len(b.wings),
          "crease_length alone", round(roofs.crease_length(poly, a), 3), "shared", round(roofs.crease_length(poly, b), 3),
          "rms", round(roofs.drawn_rms(a, poly, pts, h), 4), "->", round(roofs.drawn_rms(b, poly, pts, h), 4),
          "added (plan, > 5 cm from an old crease)", round(added.length, 3), "m")
    for g in shapely.get_parts(added):
        if g.length > 0.02:
            c = np.asarray(g.coords)
            print("    added", round(g.length, 3), np.round(c[0], 2).tolist(), "->", np.round(c[-1], 2).tolist())
