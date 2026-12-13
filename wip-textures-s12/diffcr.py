"""Reviewer #100: per building, the crease (plan) a code has and the other not. usage: diffcr.py a.pkl b.pkl"""
import pickle
import sys

import numpy as np
import shapely

A, B = pickle.load(open(sys.argv[1], "rb")), pickle.load(open(sys.argv[2], "rb"))


def union(cr):
    segs = [shapely.LineString([a, b]) for s in cr.values() for a, b in s]
    return shapely.union_all(segs) if segs else shapely.GeometryCollection()


for wid in A:
    ua, ub = union(A[wid]["creases"]), union(B[wid]["creases"])
    lost = ua.difference(ub.buffer(1e-4))
    gained = ub.difference(ua.buffer(1e-4))
    print(wid, "crease_length", round(A[wid]["crease_length"], 3), "->", round(B[wid]["crease_length"], 3),
          "lost", round(lost.length, 3), "gained", round(gained.length, 3))
    for g in shapely.get_parts(shapely.line_merge(lost) if lost.geom_type != "LineString" else lost):
        c = np.asarray(g.coords)
        if g.length > 1e-3:
            print("   lost", round(g.length, 3), np.round(c[0], 3).tolist(), "->", np.round(c[-1], 3).tolist())
    for g in shapely.get_parts(shapely.line_merge(gained) if gained.geom_type != "LineString" else gained):
        c = np.asarray(g.coords)
        if g.length > 1e-3:
            print("   gained", round(g.length, 3), np.round(c[0], 3).tolist(), "->", np.round(c[-1], 3).tolist())
