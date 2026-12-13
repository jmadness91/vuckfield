"""#127 step 3 on built glbs: for each region's roads.glb in a build root, by street top material (footway, paving,
path): the tops' plan area; for paving, the flags' distortion (each face's uv Jacobian in metres against plan metres:
the larger of |sigma - 1|), area-weighted; and at every seam two regions share, the phase of each material's texture
at their common top vertices (planar: tile; paving: a flag), so a seam draws alike.

usage: python -I m3glb.py <build root (holds <region>/roads.glb and manifest.json)> [<region> ...]"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, r"C:\source\vuckfield-textures\pipeline")
from vuckfield import textures  # noqa: E402

root = Path(sys.argv[1])
ids = sys.argv[2:] or sorted(p.name for p in root.iterdir() if (p / "roads.glb").exists())
MATS = {"M_footway": "footway", "M_paving": "paving", "M_path": "path"}
REGIONS = Path(r"C:\source\vuckfield-textures\regions")
edges, seamv = {}, {}
for rid in ids:
    d = root / rid
    m = json.loads((d / "manifest.json").read_text())
    o = m["coordinates"]["origin_bng"]
    bb = json.loads((REGIONS / f"{rid}.json").read_text())["bbox_bng"]
    scene = trimesh.load(d / "roads.glb", force="scene", process=False)
    out = {}
    for g in scene.geometry.values():
        name = getattr(g.visual.material, "name", "")
        if name not in MATS:
            continue
        mat = MATS[name]
        tile = textures.SPECS[mat].tile_m
        up = g.face_normals[:, 1] > 0.5
        f = g.faces[up]
        en = np.column_stack([g.vertices[:, 0] + o["e"], o["n"] - g.vertices[:, 2]])
        uv = np.asarray(g.visual.uv, float) * tile
        p = en[f]
        a, b = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
        plan = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
        r = out.setdefault(mat, {"m2": 0.0, "hist": np.zeros(7)})
        r["m2"] += plan.sum()
        if mat == "paving":
            q = uv[f]
            dp = np.stack([a, b], axis=2)                      # columns: plan edges
            du = np.stack([q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]], axis=2)
            ok = plan > 1e-6
            J = du[ok] @ np.linalg.inv(dp[ok])
            s = np.linalg.svd(J, compute_uv=False)
            dist = np.abs(s - 1).max(axis=1)
            bins = np.digitize(dist, [0.02, 0.05, 0.10, 0.20, 0.50, 1.0])
            r["hist"] += np.bincount(bins, plan[ok], minlength=7)
        # top vertices on the region's edge (to 1 mm): their texture phase
        used = np.unique(f)
        e, n = en[used, 0], en[used, 1]
        on = (np.minimum(np.abs(e - bb["min_e"]), np.abs(e - bb["max_e"])) < 1e-3) | \
             (np.minimum(np.abs(n - bb["min_n"]), np.abs(n - bb["max_n"])) < 1e-3)
        period = tile / 6 if mat == "paving" else tile
        for i in used[on]:
            key = (mat, round(en[i, 0] * 100), round(en[i, 1] * 100))
            seamv.setdefault(rid, {}).setdefault(key, []).append(uv[i] / period)
    line = "  ".join(f"{k} {v['m2']:.0f} m2" for k, v in sorted(out.items()))
    print(f"{rid:15} {line}")
    if "paving" in out:
        h = out["paving"]["hist"]
        print("   paving distortion m2 by bin <2% <5% <10% <20% <50% <100% >=100%:", " ".join(f"{x:.1f}" for x in h))
print("seams: common top vertices whose phase agrees (to 0.01 of a period) / common, by material")
tot = {}
for a, b in itertools.combinations(sorted(seamv), 2):
    common = set(seamv[a]) & set(seamv[b])
    if not common:
        continue
    by = {}
    for k in common:
        best = min(np.abs(((ua - ub) + 0.5) % 1 - 0.5).max() for ua in seamv[a][k] for ub in seamv[b][k])
        c = by.setdefault(k[0], [0, 0])
        c[0] += best < 0.01
        c[1] += 1
    for mat, (ok, n) in sorted(by.items()):
        t = tot.setdefault(mat, [0, 0])
        t[0] += ok
        t[1] += n
    print(f"   {a} | {b}: " + "  ".join(f"{mat} {ok}/{n}" for mat, (ok, n) in sorted(by.items())))
print("   all: " + "  ".join(f"{mat} {ok}/{n}" for mat, (ok, n) in sorted(tot.items())))
