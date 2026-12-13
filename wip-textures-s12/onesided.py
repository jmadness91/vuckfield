"""Cap apex edges (v = 0 on both ends) with no apex edge of another band on them: a cap with only one half."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, shapely
from caps import load, tri_normals
region = sys.argv[1]
parts = load(rf"c:\source\vuckfield-textures\build\regions\{region}\buildings.glb")
tot, ex, total = 0.0, [], 0.0
for name in ("roof_ridge_clay", "roof_ridge_slate"):
    V, F, uv, _ = parts[name]
    n, a = tri_normals(V, F)
    segs, owner = [], []
    for t, f in enumerate(F):
        if n[t, 2] <= 0.2: continue
        for k in range(3):
            i, j = f[k], f[(k + 1) % 3]
            if abs(uv[i, 1]) < 1e-4 and abs(uv[j, 1]) < 1e-4 and np.linalg.norm(V[i, :2] - V[j, :2]) > 1e-3:
                segs.append((V[i], V[j])); owner.append(t)
    # which side of the segment the owner triangle lies (its third vertex): partner must lie on the other side
    lines = shapely.linestrings([[a_[:2], b_[:2]] for a_, b_ in segs])
    tree = shapely.STRtree(lines)
    for s, (p, q) in enumerate(segs):
        L = float(np.linalg.norm(q[:2] - p[:2])); total += L
        f = F[owner[s]]; third = [V[v] for v in f if not (np.allclose(V[v], p) or np.allclose(V[v], q))]
        d = (q - p)[:2] / L; nrm = np.array([-d[1], d[0]])
        side = np.sign((third[0][:2] - p[:2]) @ nrm) if third else 0
        k = 7
        pts = p[:2] + np.outer(np.linspace(0.05, 0.95, k), (q - p)[:2])
        zs = p[2] + np.linspace(0.05, 0.95, k) * (q[2] - p[2])
        covered = np.zeros(k, bool)
        for j in tree.query(lines[s], predicate="dwithin", distance=2e-3):
            if j == s: continue
            a2, b2 = segs[j]
            f2 = F[owner[j]]; th2 = [V[v] for v in f2 if not (np.allclose(V[v], a2) or np.allclose(V[v], b2))]
            if th2 and np.sign((th2[0][:2] - p[:2]) @ nrm) == side: continue  # same side: same band
            u = (b2 - a2)[:2]; uu = max(u @ u, 1e-12)
            t = np.clip((pts - a2[:2]) @ u / uu, 0, 1)
            near = np.linalg.norm(a2[:2] + t[:, None] * u - pts, axis=1) < 2e-3
            near &= np.abs(a2[2] + t * (b2[2] - a2[2]) - zs) < 5e-3
            covered |= near
        miss = (~covered).mean() * L
        if miss > 0.05:
            tot += miss; ex.append((round(miss, 2), np.round((p + q) / 2, 2).tolist()))
print(region, json.dumps({"apex_len_m": round(total, 1), "one_sided_m": round(tot, 2), "examples": sorted(ex, reverse=True)[:6]}))
