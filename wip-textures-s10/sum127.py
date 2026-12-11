"""#127 step 2 gate: over every region of a build, roads.glb's tops by material (plan m^2) against the manifest's
paved_m2 by piece, skirts by material (m^2) and the kerb's run (its top edges, m), triangles; and roads.glb's and
buildings.glb's sizes against a baseline build root.

usage: python -I sum127.py <build root> <baseline build root>"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

root, base = Path(sys.argv[1]), Path(sys.argv[2])
tot = {}
pieces = {}
sizes = {"roads": [0, 0], "buildings": [0, 0]}
for d in sorted((root / "regions").iterdir()):
    if not (d / "manifest.json").exists():
        continue
    m = json.loads((d / "manifest.json").read_text())
    for k, v in (m["counts"].get("paved_m2") or {}).items():
        pieces[k] = pieces.get(k, 0.0) + v
    for g in trimesh.load(d / "roads.glb", force="scene", process=False).geometry.values():
        name = g.visual.material.name
        up = g.face_normals[:, 1] > 0.5
        side = np.abs(g.face_normals[:, 1]) < 0.1
        t = g.triangles[:, :, [0, 2]]
        a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        plan = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
        r = tot.setdefault(name, {"top": 0.0, "side": 0.0, "run": 0.0, "tris": 0})
        r["top"] += float(plan[up].sum())
        r["side"] += float(g.area_faces[side].sum())
        r["tris"] += len(g.faces)
        if side.any():  # the run of a skirt: each quad's top edge (its two highest corners), in plan
            f = g.faces[side]
            v = g.vertices[f]
            hi = np.argsort(v[:, :, 1], axis=1)[:, 1:]  # the two highest corners of each triangle
            p = np.take_along_axis(v, hi[:, :, None], axis=1)[:, :, [0, 2]]
            r["run"] += float(np.linalg.norm(p[:, 0] - p[:, 1], axis=1).sum()) / 2  # two triangles a quad
    for k in sizes:
        sizes[k][0] += (base / "regions" / d.name / f"{k}.glb").stat().st_size
        sizes[k][1] += (d / f"{k}.glb").stat().st_size
print("pieces (manifest paved_m2):", {k: round(v, 1) for k, v in pieces.items()})
for name, r in sorted(tot.items()):
    print(f"{name:12} top {r['top']:11.1f} m^2  side {r['side']:9.1f} m^2  run ~{r['run']:9.0f} m  tris {r['tris']:9}")
for k, (b, a) in sizes.items():
    print(f"{k}.glb: {b / 1e6:.1f} MB -> {a / 1e6:.1f} MB ({(a - b) / 1e6:+.1f} MB, {100 * (a - b) / b:+.1f} %)")
