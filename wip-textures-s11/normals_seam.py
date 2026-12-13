"""Reviewer #127 step 3: where the paving's top has two vertices at one place (a chain's edge: vertices of its own),
the angle between their normals as written in the glb (Unreal imports them): a shading seam if large. Also the same
for main's build (no such vertices expected inside the paving).

usage: python -I normals_seam.py <regions root> <region> [...]"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

root = Path(sys.argv[1])
for rid in sys.argv[2:]:
    o = json.loads((root / rid / "manifest.json").read_text())["coordinates"]["origin_bng"]
    scene = trimesh.load(root / rid / "roads.glb", force="scene", process=False)
    for g in scene.geometry.values():
        if getattr(g.visual.material, "name", "") != "M_paving":
            continue
        up = g.face_normals[:, 1] > 0.5
        if not up.any():
            continue
        used = np.unique(np.asarray(g.faces)[up])
        v = np.asarray(g.vertices)[used]
        nrm = np.asarray(g.vertex_normals)[used]
        k = np.round(v * 1e4).astype(np.int64)
        _, inv, cnt = np.unique(k, axis=0, return_inverse=True, return_counts=True)
        inv = inv.ravel()
        dup = cnt[inv] > 1
        if not dup.any():
            print(f"{rid}: no doubled top vertices")
            continue
        ang, at = [], []
        for grp in np.unique(inv[dup]):
            idx = np.flatnonzero(inv == grp)
            nn = nrm[idx]
            c = np.clip(nn @ nn.T, -1, 1)
            ang.append(np.degrees(np.arccos(c.min())))
            at.append((round(v[idx[0], 0] + o["e"], 1), round(o["n"] - v[idx[0], 2], 1)))
        ang = np.array(ang)
        print(f"{rid}: places with doubled top vertices {len(ang)}; normal angle between them: median "
              f"{np.median(ang):.3f} deg, 95% {np.percentile(ang, 95):.3f}, max {ang.max():.3f}; over 1 deg "
              f"{int((ang > 1).sum())}, over 5 deg {int((ang > 5).sum())}")
        for i in np.argsort(-ang)[:6]:
            print(f"    {ang[i]:.1f} deg at {at[i]}")
