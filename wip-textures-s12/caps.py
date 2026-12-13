"""Caps and roof UVs on built buildings.glb (glTF y-up -> z-up local metres)."""
import sys, json
import numpy as np
import trimesh, shapely
from collections import Counter

RIDGE_CAP_M, CAP_RISE, CAP_FOOT = 0.16, 0.09, 0.025
TILE = {"roof_clay": (2.2, 2.2), "roof_slate": (2.2, 2.2), "roof_felt": (8.0, 8.0), "roof_metal": (2.5, 2.5),
        "roof_ridge_clay": (1.8, 0.16), "roof_ridge_slate": (1.8, 0.16)}

def load(path):
    sc = trimesh.load(path, force="scene", process=False)
    out = {}
    for g in sc.geometry.values():
        name = g.visual.material.name.removeprefix("M_")
        V = np.asarray(g.vertices, float)
        V = np.column_stack([V[:, 0], -V[:, 2], V[:, 1]])
        uv = np.asarray(g.visual.uv, float) if getattr(g.visual, "uv", None) is not None else None
        out[name] = (V, np.asarray(g.faces), uv, np.asarray(g.vertex_normals) if True else None)
    return out

def tri_normals(V, F):
    t = V[F]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-15)[:, None], 0.5 * a

def roof_index(parts):
    tris = []
    for name in ("roof_clay", "roof_slate", "roof_felt", "roof_metal"):
        if name in parts:
            V, F, _, _ = parts[name]
            tris.append(V[F])
    T = np.concatenate(tris)
    polys = shapely.polygons(T[:, :, :2])
    ok = shapely.area(polys) > 1e-10
    T, polys = T[ok], polys[ok]
    return T, shapely.STRtree(polys)

def z_at(T, tree, pts):
    """For each plan point: list of roof z's at it."""
    pts = np.asarray(pts)
    q = tree.query(shapely.points(pts), predicate="intersects")
    res = [[] for _ in range(len(pts))]
    for i, j in zip(*q):
        t = T[j]
        p = pts[i]
        a, b, c = t[0, :2], t[1, :2], t[2, :2]
        M = np.array([b - a, c - a]).T
        try:
            l1, l2 = np.linalg.solve(M, p - a)
        except np.linalg.LinAlgError:
            continue
        res[i].append(t[0, 2] + l1 * (t[1, 2] - t[0, 2]) + l2 * (t[2, 2] - t[0, 2]))
    return res

def main(region, root):
    parts = load(f"{root}/build/regions/{region}/buildings.glb")
    T, tree = roof_index(parts)
    rep = {"region": region}
    capsV, capsF = [], []
    for name in ("roof_ridge_clay", "roof_ridge_slate"):
        if name in parts:
            V, F, uv, _ = parts[name]
            capsF.append(F + sum(len(v) for v in capsV)); capsV.append(V)
    V = np.concatenate(capsV); F = np.concatenate(capsF)
    n, area = tri_normals(V, F)
    top = n[:, 2] > 0.2
    rep["cap_tris"] = int(len(F)); rep["cap_top"] = int(top.sum()); rep["cap_side"] = int((~top).sum())
    rep["cap_down_facing"] = int((n[:, 2] < -0.2).sum())
    rep["cap_top_area_m2"] = round(float(area[top].sum()), 1)
    rep["cap_tiny_tris(<1e-6)"] = int((area < 1e-6).sum())
    # duplicates
    keys = [tuple(sorted(map(tuple, np.round(t, 3)))) for t in V[F]]
    c = Counter(keys)
    rep["cap_dup_tris"] = int(sum(v - 1 for v in c.values() if v > 1))
    # clearance over the roof at top triangles' centroids and corners pulled in
    TT = V[F[top]]
    cen = TT.mean(axis=1)
    samples = [cen] + [0.8 * TT[:, k] + 0.2 * cen for k in range(3)]
    stats = {"no_roof": 0, "roof_above": 0, "low(<2cm)": 0, "high(>9.5cm)": 0}
    bad = []
    clear_all = []
    for S in samples:
        zs = z_at(T, tree, S[:, :2])
        for i, (p, z) in enumerate(zip(S, zs)):
            if not z:
                stats["no_roof"] += 1; bad.append(("no_roof", p.tolist())); continue
            z = np.array(z)
            above = z[z > p[2] + 1e-3]
            below = z[z <= p[2] + 1e-3]
            if len(above):
                stats["roof_above"] += 1; bad.append(("roof_above", p.tolist(), float(above.max() - p[2])))
            if len(below):
                cl = p[2] - below.max()
                clear_all.append(cl)
                if cl < 0.02: stats["low(<2cm)"] += 1; bad.append(("low", p.tolist(), float(cl)))
                if cl > 0.095: stats["high(>9.5cm)"] += 1; bad.append(("high", p.tolist(), float(cl)))
    clear_all = np.array(clear_all)
    rep["clearance"] = stats
    rep["clearance_pct"] = [round(float(x), 4) for x in np.percentile(clear_all, [0, 0.1, 1, 50, 99, 99.9, 100])]
    # plan overlap of top triangles
    P = shapely.polygons(TT[:, :, :2])
    okp = shapely.area(P) > 1e-9
    idx = np.flatnonzero(okp)
    t2 = shapely.STRtree(P[idx])
    a, b = t2.query(P[idx], predicate="intersects")
    m = a < b
    ov = []
    for i, j in zip(idx[a[m]], idx[b[m]]):
        inter = shapely.intersection(P[i], P[j])
        ar = shapely.area(inter)
        if ar > 1e-5:
            # heights at the overlap's centroid
            cpt = np.asarray(shapely.centroid(inter).coords[0])
            def zt(t):
                A = np.array([t[1, :2] - t[0, :2], t[2, :2] - t[0, :2]]).T
                l = np.linalg.solve(A, cpt - t[0, :2])
                return t[0, 2] + l[0] * (t[1, 2] - t[0, 2]) + l[1] * (t[2, 2] - t[0, 2])
            dz = abs(zt(TT[i]) - zt(TT[j]))
            ov.append((ar, dz, cpt.tolist()))
    rep["cap_overlaps(>0.1cm2)"] = len(ov)
    rep["cap_overlaps_close(dz<2cm)"] = sum(1 for o in ov if o[1] < 0.02)
    rep["cap_overlap_area_m2"] = round(sum(o[0] for o in ov), 4)
    rep["cap_overlap_examples"] = sorted(ov, key=lambda o: -o[0])[:6]
    rep["bad_examples"] = {k: [b for b in bad if b[0] == k][:5] for k in ("no_roof", "roof_above", "low", "high")}
    json.dump(rep, sys.stdout, indent=1, default=float)
    print()
    np.save(f"caps_{region}_bad.npy", np.array([b[1] for b in bad]) if bad else np.zeros((0, 3)))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else r"c:\source\vuckfield-textures")
