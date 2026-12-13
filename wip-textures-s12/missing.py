"""Convex creases on the drawn tiled roofs (T-junction-proof: overlapping collinear edges of triangles on opposite
sides), and how much of each the caps cover."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, shapely
from caps import load, tri_normals, roof_index, z_at

def main(region, root=r"c:\source\vuckfield-textures"):
    parts = load(f"{root}/build/regions/{region}/buildings.glb")
    Vs, Fs = [], []
    for name in ("roof_clay", "roof_slate"):
        if name in parts:
            V, F, _, _ = parts[name]
            Fs.append(F + sum(len(v) for v in Vs)); Vs.append(V)
    V = np.concatenate(Vs); F = np.concatenate(Fs)
    n, area = tri_normals(V, F)
    keep = area > 1e-4
    F, n = F[keep], n[keep]
    pitch = np.degrees(np.arccos(np.clip(n[:, 2], -1, 1)))
    E = []  # (tri, a, b, third)
    for t, f in enumerate(F):
        for k in range(3):
            E.append((t, V[f[k]], V[f[(k + 1) % 3]], V[f[(k + 2) % 3]]))
    lines = shapely.linestrings([[e[1][:2], e[2][:2]] for e in E])
    tree = shapely.STRtree(lines)
    qa, qb = tree.query(lines, predicate="dwithin", distance=2e-3)
    m = qa < qb
    qa, qb = qa[m], qb[m]
    creases = []
    for i, j in zip(qa, qb):
        ti, a, b, c = E[i]; tj, a2, b2, c2 = E[j]
        if ti == tj:
            continue
        d = b - a; L = np.linalg.norm(d)
        if L < 1e-3: continue
        u = d / L
        # endpoints of j on i's 3D line
        def off(p): return np.linalg.norm((p - a) - ((p - a) @ u) * u)
        if off(a2) > 2e-3 or off(b2) > 2e-3: continue
        s = sorted([(a2 - a) @ u, (b2 - a) @ u])
        lo, hi = max(0.0, s[0]), min(L, s[1])
        if hi - lo < 0.02: continue
        # opposite sides in plan
        pn = np.array([-u[1], u[0]])
        si, sj = (c[:2] - a[:2]) @ pn, (c2[:2] - a[:2]) @ pn
        if si * sj >= 0: continue
        ang = np.degrees(np.arccos(np.clip(n[ti] @ n[tj], -1, 1)))
        if ang < 20 or pitch[ti] < 12 or pitch[tj] < 12: continue
        convex = (c2 - a) @ n[ti] < 0
        if not convex: continue
        creases.append((a + lo * u, a + hi * u))
    # caps' crease segments
    T, rtree = roof_index(parts)
    cV, cF = [], []
    for name in ("roof_ridge_clay", "roof_ridge_slate"):
        if name in parts:
            Vc, Fc, _, _ = parts[name]
            cF.append(Fc + sum(len(v) for v in cV)); cV.append(Vc)
    CV = np.concatenate(cV); CF = np.concatenate(cF)
    cn, _ = tri_normals(CV, CF)
    top = CF[cn[:, 2] > 0.2]
    capP = shapely.polygons(CV[top][:, :, :2])
    capP = capP[shapely.area(capP) > 1e-10]
    ctree = shapely.STRtree(capP)
    total = miss = 0.0
    bad = []
    for a, b in creases:
        L = np.linalg.norm(b[:2] - a[:2])
        k = max(2, int(L / 0.1) + 1)
        pts = a[:2] + np.outer(np.linspace(0.02, 0.98, k), b[:2] - a[:2])
        q = ctree.query(shapely.points(pts), predicate="dwithin", distance=0.01)
        hit = np.zeros(k, bool); hit[np.unique(q[0])] = True
        total += L; mm = (~hit).mean() * L; miss += mm
        if mm > 0.25:
            bad.append((round(float(mm), 2), [round(float(x), 2) for x in (a + b) / 2]))
    # merge duplicates (an edge pair appears once per triangle pair)
    out = {"region": region, "convex_tiled_crease_m": round(total, 1), "uncapped_m": round(miss, 1),
           "uncapped_share": round(miss / max(total, 1e-9), 3), "uncapped_segments(>0.25m)": len(bad),
           "examples": sorted(bad, reverse=True)[:15]}
    json.dump(out, sys.stdout, indent=1); print()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"missing_{region}_all.json"), "w") as f:
        json.dump(bad, f)

main(sys.argv[1])
