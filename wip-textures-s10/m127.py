"""#127 step 2: what roads.glb draws, by material, in a build root: tops' plan area (m^2), skirts' area and the length
of their tops (m), vertex counts; and the manifest's paved_m2 by piece, to compare. With --spots, the largest path
tops' centres (BNG), to place cameras.

usage: python -I m127.py <build root (holds regions/)> <region> [...] [--spots]"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

root = Path(sys.argv[1])
spots = "--spots" in sys.argv
ids = [a for a in sys.argv[2:] if not a.startswith("--")]
for rid in ids:
    d = root / "regions" / rid
    m = json.loads((d / "manifest.json").read_text())
    o = m["coordinates"]["origin_bng"]
    print(f"== {rid}: paved_m2 {m['counts'].get('paved_m2')}")
    scene = trimesh.load(d / "roads.glb", force="scene", process=False)
    by = {}
    for g in scene.geometry.values():
        name = getattr(g.visual.material, "name", "")
        up = g.face_normals[:, 1] > 0.5
        side = np.abs(g.face_normals[:, 1]) < 0.1
        t = g.triangles[:, :, [0, 2]]
        a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        plan = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
        r = by.setdefault(name, {"top_m2": 0.0, "side_m2": 0.0, "verts": 0, "meshes": 0, "colours": 0})
        r["top_m2"] += float(plan[up].sum())
        r["side_m2"] += float(g.area_faces[side].sum())
        r["verts"] += len(g.vertices)
        r["meshes"] += 1
        r["colours"] += int("color" in getattr(g.visual, "vertex_attributes", {}))
        if spots and name == "M_path":
            c = g.triangles_center[up]
            e, n = c[:, 0] + o["e"], o["n"] - c[:, 2]
            cell = np.floor(np.column_stack([e, n]) / 20).astype(int)
            keys, inv = np.unique(cell, axis=0, return_inverse=True)
            area = np.bincount(inv.ravel(), plan[up])
            for k in np.argsort(area)[::-1][:8]:
                print(f"   path cell {keys[k] * 20 + 10} {area[k]:.0f} m^2")
    for name, r in sorted(by.items()):
        print(f"   {name:14} top {r['top_m2']:10.1f} m^2  side {r['side_m2']:9.1f} m^2  verts {r['verts']:8}  "
              f"meshes {r['meshes']}  coloured {r['colours']}")
