"""Each cap crease segment (glb): what the drawn roof does across it: ridge/hip, pitch break, valley."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, shapely
from caps import load, tri_normals, roof_index, z_at

def main(region, root=r"c:\source\vuckfield-textures", D=0.03):
    parts = load(f"{root}/build/regions/{region}/buildings.glb")
    T, tree = roof_index(parts)
    out = {"region": region}
    cV, cF = [], []
    for name in ("roof_ridge_clay", "roof_ridge_slate"):
        if name in parts:
            Vc, Fc, _, _ = parts[name]
            cF.append(Fc + sum(len(v) for v in cV)); cV.append(Vc)
    CV = np.concatenate(cV); CF = np.concatenate(cF)
    cn, ca = tri_normals(CV, CF)
    top = cn[:, 2] > 0.2
    cU = np.concatenate([parts[nm][2] for nm in ("roof_ridge_clay", "roof_ridge_slate") if nm in parts])
    hi = np.abs(cU[:, 1]) < 1e-4  # v = 0: the apex line (the crease), read from the cap's own UVs
    segs = {}
    for f in CF[top]:
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            if hi[a] and hi[b]:
                pa, pb = CV[a].round(3), CV[b].round(3)
                key = tuple(sorted((tuple(pa), tuple(pb))))
                if np.linalg.norm(pa[:2] - pb[:2]) > 1e-3:
                    segs[key] = (CV[a], CV[b])
    mids, perps, Ls, zc = [], [], [], []
    for a, b in segs.values():
        d = (b - a)[:2]; L = np.linalg.norm(d)
        p = np.array([-d[1], d[0]]) / L
        mids.append((a[:2] + b[:2]) / 2); perps.append(p); Ls.append(L); zc.append((a[2] + b[2]) / 2 - 0.09)
    mids, perps, Ls, zc = map(np.array, (mids, perps, Ls, zc))
    def roofz(P, zref):
        r = z_at(T, tree, P)
        return np.array([max([z for z in zz if z <= zr + 0.5], default=np.nan) for zz, zr in zip(r, zref)])
    zp = roofz(mids + D * perps, zc + 1.0); zm = roofz(mids - D * perps, zc + 1.0)
    dp, dm = zp - zc, zm - zc
    ok = np.isfinite(dp) & np.isfinite(dm)
    tol = 0.002
    ridge = ok & (dp < -tol) & (dm < -tol)
    valley = ok & (dp > tol) & (dm > tol)
    brk = ok & ~ridge & ~valley & ((dp + dm) < -tol) & ((dp > tol) | (dm > tol))
    flatish = ok & ~ridge & ~valley & ~brk
    out["segments"] = len(Ls); out["crease_len_m"] = round(float(Ls.sum()), 1)
    for nm, m in (("ridge_or_hip", ridge), ("pitch_break", brk), ("valley", valley), ("other", flatish), ("edge(no roof one side)", ~ok)):
        out[nm + "_m"] = round(float(Ls[m].sum()), 1)
    def ex(m):
        idx = np.argsort(-Ls * m)[:8]
        return [(round(float(Ls[i]), 2), mids[i].round(2).tolist(), round(float(zc[i]), 2), round(float(dp[i]), 3), round(float(dm[i]), 3)) for i in idx if m[i]]
    out["valley_examples"] = ex(valley); out["break_examples"] = ex(brk); out["other_examples"] = ex(flatish)
    json.dump(out, sys.stdout, indent=1); print()
    json.dump({"valley": [(float(Ls[i]), mids[i].tolist()) for i in np.flatnonzero(valley)], "break": [(float(Ls[i]), mids[i].tolist()) for i in np.flatnonzero(brk)]}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"kinds4_{region}_all.json"), "w"))

main(sys.argv[1])
