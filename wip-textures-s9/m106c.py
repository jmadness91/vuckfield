"""#106 measure: do the roof courses of two touching houses with the same tiles line up across their party wall?

On a region's captured building_meshes inputs (b16's cap131.py pickles), each house's roof is drawn as building_meshes
draws it (building_roof, its base from the ground, roofs.building_part_groups' "roof" group: the tiled slopes, uv in
metres). Along every party wall (two outlines sharing at least 1 m of boundary), every 0.25 m, where both roofs stand
within 1 cm of each other (they meet), the courses' phase difference: (v_a - v_b) / gauge, wrapped to [-0.5, 0.5].
Also, per tiled slope piece, where its lowest edge (its eave as drawn) falls in a course: 0 is a whole course.

mode: "eave" (the code as it is) or "abs" (#106's candidate: v = z / sin(pitch), courses at absolute heights).

usage: python -I m106.py <pipeline dir> <cap.pkl> <mode> [<out.json>]"""
import json
import pickle
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
import shapely  # noqa: E402

from vuckfield import meshes, photos, roofs  # noqa: E402

cap, mode = sys.argv[2], sys.argv[3]
out_json = sys.argv[4] if len(sys.argv) > 4 else None
if mode == "abs":
    orig = roofs._roof_uv

    def abs_uv(v3, f, eave_z=None, frame=None, flat=False):
        uv = orig(v3, f, None, frame, flat)
        if not len(f):
            return uv
        n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
        n = n[np.argmax(np.linalg.norm(n, axis=1))]
        n = n / np.linalg.norm(n)
        h = float(np.hypot(n[0], n[1]))
        if flat or h < 1e-6:
            return uv
        return np.column_stack([uv[:, 0], v3[:, 2] / h])
    roofs._roof_uv = abs_uv
elif mode != "eave":
    raise SystemExit(f"mode {mode}?")

t0 = time.time()
with open(cap, "rb") as fh:
    d = pickle.load(fh)
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = kw.get("fitted", args[3] if len(args) > 3 else None) or {}
choices = kw.get("choices") or {}
seen = kw.get("seen") or {}
ox, oy = region.origin_e, region.origin_n
polys = [w.polygon() for w in ways]
tree = shapely.STRtree(polys)
pairs = []
for i, j in zip(*tree.query(polys, predicate="touches")):
    if i < j:
        line = polys[i].boundary.intersection(polys[j].boundary)
        if line.length >= 1.0:
            pairs.append((int(i), int(j), line))
need = sorted({i for i, _, _ in pairs} | {j for _, j, _ in pairs})
drawn = {}
for k in need:
    w = ways[k]
    roof = meshes.building_roof(w, surface, fitted)
    ring = np.asarray(w.polygon().exterior.segmentize(meshes.WALL_STEP_M).coords)
    base = float(surface.sample(ring[:, 0], ring[:, 1]).min()) - meshes.BUILDING_SINK_M
    g = roofs.building_part_groups(w.polygon(), roof, base, (ox, oy))["roof"]
    mat = choices[w.id][0] if w.id in choices else meshes.roof_material(w, roof, seen.get(w.id))
    drawn[k] = (g, mat)


def at(g, pts):
    """(z, v) of roof part g at local plan points (nan off it): the triangle the point is most inside, 5 mm slack."""
    z = np.full(len(pts), np.nan)
    v = np.full(len(pts), np.nan)
    nn = np.full((len(pts), 3), np.nan)
    if not len(g.faces):
        return z, v, nn
    t = g.verts[g.faces]
    tris = shapely.polygons(t[:, :, :2])
    pi, ti = shapely.STRtree(tris).query(shapely.points(pts), predicate="dwithin", distance=0.005)
    best = np.full(len(pts), -np.inf)
    for p, k in zip(pi, ti):
        a, b, c = t[k, :, :2]
        m = np.column_stack([b - a, c - a])
        if abs(np.linalg.det(m)) < 1e-12:
            continue
        l1, l2 = np.linalg.solve(m, pts[p] - a)
        lam = np.array([1 - l1 - l2, l1, l2])
        if lam.min() > best[p]:
            best[p] = lam.min()
            z[p] = lam @ t[k, :, 2]
            v[p] = lam @ g.uv[g.faces[k], 1]
            q = np.cross(t[k, 1] - t[k, 0], t[k, 2] - t[k, 0])
            nn[p] = q / np.linalg.norm(q)
    return z, v, nn


walls, samples, worst = [], [], []
for i, j, line in pairs:
    (ga, ma), (gb, mb) = drawn[i], drawn[j]
    if ma != mb or ma not in ("roof_clay", "roof_slate") or not len(ga.faces) or not len(gb.faces):
        continue
    gauge = photos.KINDS[ma].course_m
    lines = list(getattr(line, "geoms", [line]))
    pts = []
    for ln in lines:
        if ln.length <= 0 or ln.geom_type not in ("LineString", "LinearRing"):
            continue
        s = np.arange(0.125, ln.length, 0.25)
        pts += [ln.interpolate(x).coords[0] for x in s]
    if not pts:
        continue
    loc = np.asarray(pts) - (ox, oy)
    za, va, na = at(ga, loc)
    zb, vb, nb = at(gb, loc)
    meet = np.isfinite(za) & np.isfinite(zb) & (np.abs(za - zb) < 0.01)
    meet &= np.einsum("ij,ij->i", np.nan_to_num(na), np.nan_to_num(nb)) > np.cos(np.radians(1.0))  # one plane
    if meet.sum() < 2:
        continue
    dph = (va[meet] - vb[meet]) / gauge
    dph = (dph + 0.5) % 1.0 - 0.5
    walls.append(float(np.median(np.abs(dph))))
    mid = len(loc) // 2
    k0 = np.nonzero(meet)[0][len(np.nonzero(meet)[0]) // 2]
    worst.append((float(np.median(np.abs(dph))), ways[i].id, ways[j].id, ma,
                  round(float(loc[k0, 0] + ox), 2), round(float(loc[k0, 1] + oy), 2), round(float(za[k0]), 2),
                  [round(float(x), 3) for x in na[k0]], int(meet.sum())))
    samples.extend(np.abs(dph).tolist())
eave_phase = []
for k, (g, mat) in drawn.items():
    if mat not in ("roof_clay", "roof_slate") or not len(g.faces):
        continue
    gauge = photos.KINDS[mat].course_m
    vv = g.uv[g.faces, 1]
    lowest = vv.min()  # the part's lowest v: its eaves' (every slope of a house: rough, one value per house)
    eave_phase.append(float((lowest / gauge) % 1.0))
walls, samples, eave_phase = np.array(walls), np.array(samples), np.array(eave_phase)
res = {"region": region.id, "mode": mode, "pairs_touching": len(pairs), "walls_meeting_same_tiles": int(len(walls)),
       "walls_median_within_0.1": round(float((walls < 0.1).mean()), 3) if len(walls) else None,
       "walls_median_within_0.25": round(float((walls < 0.25).mean()), 3) if len(walls) else None,
       "samples": int(len(samples)),
       "samples_within_0.1": round(float((samples < 0.1).mean()), 3) if len(samples) else None,
       "houses_lowest_v_whole_course_within_0.05": round(float(((eave_phase < 0.05) | (eave_phase > 0.95)).mean()), 3)
       if len(eave_phase) else None,
       "seconds": round(time.time() - t0, 1)}
print(json.dumps(res))
for w in sorted(worst, reverse=True)[:12]:
    print('WALL', w)
if out_json:
    with open(out_json, "w") as fh:
        json.dump(res, fh)
