"""#100: every capped building of a captured region through a code root's `roofs.ridge_caps`, measured per building:
- apex: the caps' crease segments (top faces' edges with v = 0 at both ends), plan metres, each side counted once;
- kinds: each apex segment judged on the roof's faces 3 cm either side (the s4 reviewer's kinds4, on the faces):
  ridge (falls both ways), break (falls one way: a change of pitch), valley, edge (no roof one side);
- one-sided: apex length with no apex edge of the other side's band on it (the s4 reviewer's onesided);
- open: edges of the caps used by one triangle, more than 3 mm over the roof, not matched by another band's edge
  (buildings' analyse2), with their length and the highest end's height over the roof.
usage: python -I capm.py <code root> <capture.pkl> <out.json>"""
import json
import math
import pickle
import sys
from collections import Counter
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Point  # noqa: E402
from vuckfield import meshes, roofs, textures  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
choices = kw.get("choices") or {}
seen = kw.get("seen") or {}
shops = kw.get("shops") or frozenset()
O = (region.origin_e, region.origin_n)
D = 0.03


def face_z(faces, polys, tree, p):
    """The drawn roof's height at plan point p: the highest face covering it (None: no roof)."""
    zs = [roofs._plane_z(faces[j][1], p) for j in tree.query(Point(p)) if polys[j].covers(Point(p))]
    return max(zs) if zs else None


rows = []
for way in ways:
    roof = meshes.building_roof(way, surface, fitted)
    material = choices[way.id][0] if way.id in choices else meshes.roof_material(way, roof, seen.get(way.id))
    if textures.ridge_of(material) is None:
        continue
    caps = roofs.ridge_caps(way.polygon(), roof, O)
    if not len(caps.faces):
        continue
    _, _, faces = roofs._local_roof(way.polygon(), roof, O)
    polys = [f for f, _, _ in faces]
    tree = shapely.STRtree(polys)
    V, F, UV = caps.verts, caps.faces, caps.uv
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    top = nn[:, 2] > 0.2
    hi = np.abs(UV[:, 1]) < 1e-4
    segs, owner = {}, []
    apex = []  # (a, b, third vertex of its triangle)
    for ti in np.flatnonzero(top):
        f = F[ti]
        for k in range(3):
            a, b, c = f[k], f[(k + 1) % 3], f[(k + 2) % 3]
            if hi[a] and hi[b] and np.linalg.norm(V[a, :2] - V[b, :2]) > 1e-3:
                apex.append((V[a], V[b], V[c]))
    kinds = Counter()
    break_xy = []
    seen_seg = {}
    for a, b, _ in apex:
        key = tuple(sorted((tuple(np.round(a[:2], 3)), tuple(np.round(b[:2], 3)))))  # plan: both halves once
        seen_seg[key] = (a, b)
    for a, b in seen_seg.values():
        dd = (b - a)[:2]
        L = float(np.linalg.norm(dd))
        perp = np.array([-dd[1], dd[0]]) / L
        zc = (a[2] + b[2]) / 2 - roofs.CAP_RISE_M
        res = []
        for f in (0.25, 0.5, 0.75):
            m = a[:2] + f * dd
            zp, zm = face_z(faces, polys, tree, m + D * perp), face_z(faces, polys, tree, m - D * perp)
            zc_f = a[2] + f * (b[2] - a[2]) - roofs.CAP_RISE_M
            if zp is None or zm is None:
                res.append("edge")
                continue
            dp, dm = zp - zc_f, zm - zc_f
            tol = 0.002
            if dp < -tol and dm < -tol:
                res.append("ridge")
            elif dp > tol and dm > tol:
                res.append("valley")
            elif dp + dm < -tol and (dp > tol or dm > tol):
                res.append("break")
            else:
                res.append("other")
        for r in res:
            kinds[r] += L / 3
        if "break" in res:
            break_xy.append([round(L * res.count("break") / 3, 2), *np.round(a[:2] + O, 2).tolist(),
                             *np.round(b[:2] + O, 2).tolist()])
    # one-sided
    lines = [shapely.LineString([a[:2], b[:2]]) for a, b, _ in apex]
    ltree = shapely.STRtree(lines) if lines else None
    one = 0.0
    one_xy = []
    for s, (p, q, c) in enumerate(apex):
        L = float(np.linalg.norm(q[:2] - p[:2]))
        dd = (q - p)[:2] / L
        nrm = np.array([-dd[1], dd[0]])
        side = np.sign((c[:2] - p[:2]) @ nrm)
        kk = 7
        fr = np.linspace(0.05, 0.95, kk)
        pts = p[:2] + np.outer(fr, (q - p)[:2])
        zs = p[2] + fr * (q[2] - p[2])
        covered = np.zeros(kk, bool)
        for j in ltree.query(lines[s], predicate="dwithin", distance=2e-3):
            if j == s:
                continue
            a2, b2, c2 = apex[j]
            if np.sign((c2[:2] - p[:2]) @ nrm) == side:
                continue
            u = (b2 - a2)[:2]
            uu = max(u @ u, 1e-12)
            tt = np.clip((pts - a2[:2]) @ u / uu, 0, 1)
            near = np.linalg.norm(a2[:2] + tt[:, None] * u - pts, axis=1) < 2e-3
            near &= np.abs(a2[2] + tt * (b2[2] - a2[2]) - zs) < 5e-3
            covered |= near
        miss = float((~covered).mean() * L)
        if miss > 0.05:
            one += miss
            one_xy.append([round(miss, 2), *np.round((p[:2] + q[:2]) / 2 + O, 2).tolist()])
    # open edges (buildings' analyse2)
    key = {}
    idx = np.array([key.setdefault(tuple(np.round(p, 5)), i) for i, p in enumerate(V)])
    FF = idx[F]
    edges = Counter()
    for f in FF:
        for a_, b_ in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            edges[(min(a_, b_), max(a_, b_))] += 1
    open_all = [(i, j) for (i, j), c in edges.items() if c == 1]

    def over(p):
        zs =[roofs._plane_z(faces[j][1], p[:2]) for j in tree.query(Point(p[:2]).buffer(2e-3))
              if polys[j].distance(Point(p[:2])) <= 2e-3]
        below = [zz for zz in zs if zz <= p[2] + 3e-3]
        return p[2] - max(below) if below else np.nan

    h = {}
    A = np.array([V[i] for i, j in open_all]).reshape(-1, 3)
    B = np.array([V[j] for i, j in open_all]).reshape(-1, 3)
    open_len, open_gap, open_xy = 0.0, 0.0, []
    for k, (i, j) in enumerate(open_all):
        for v in (i, j):
            if v not in h:
                h[v] = over(V[v])
        if not (max(h[i], h[j]) > 3e-3):
            continue
        P = V[i] + np.array([0.25, 0.5, 0.75])[:, None] * (V[j] - V[i])
        AB = B - A
        L2 = np.maximum((AB ** 2).sum(1), 1e-18)
        ok = True
        for pt in P:
            tt = np.clip(((pt - A) * AB).sum(1) / L2, 0, 1)
            dd = np.linalg.norm(A + tt[:, None] * AB - pt, axis=1)
            dd[k] = np.inf
            if dd.min() >= 5e-4:
                ok = False
                break
        if ok:
            continue
        L = float(np.linalg.norm(V[i] - V[j]))
        open_len += L
        open_gap = max(open_gap, float(max(h[i], h[j])))
        open_xy.append([round(L, 3), *np.round(V[i, :2] + O, 2).tolist()])
    hv = np.array([over(p) for p in V])  # every cap vertex's height over the roof below it (analyse2's float_)
    float_n = int(np.sum(hv > roofs.CAP_RISE_M + 0.01))
    float_max = float(np.nanmax(hv)) if len(hv) else 0.0
    apex_m = sum(float(np.linalg.norm(b[:2] - a[:2])) for a, b in seen_seg.values())
    rows.append(dict(id=way.id, apex_m=apex_m, kinds={k: round(v, 3) for k, v in kinds.items()},
                     one_sided_m=round(one, 3), one_xy=sorted(one_xy, reverse=True)[:4],
                     open_m=round(open_len, 3), open_gap=round(open_gap, 3),
                     open_xy=sorted(open_xy, reverse=True)[:4], break_xy=sorted(break_xy, reverse=True)[:4],
                     faces=int(len(F)), float_n=float_n,
                     float_max=round(float_max, 3)))
tot = Counter()
for r in rows:
    tot["apex_m"] += r["apex_m"]
    tot["one_sided_m"] += r["one_sided_m"]
    tot["open_m"] += r["open_m"]
    tot["open_bldgs"] += r["open_m"] > 0
    tot["faces"] += r["faces"]
    tot["float_n"] += r["float_n"]
    tot["float_bldgs"] += r["float_n"] > 0
    for k, v in r["kinds"].items():
        tot[k + "_m"] += v
json.dump({"region": region.id, "total": tot, "rows": rows}, open(sys.argv[3], "w"))
print(region.id, len(rows), {k: round(v, 2) for k, v in tot.items()})
