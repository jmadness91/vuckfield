"""UV ranges per material in built glbs, and the error float16 storage (Unreal's default) puts on them.

usage: python -I uv_range.py <glb> [<glb> ...]
For each material: |u|,|v| max (in tiles) and the worst float16 rounding error in tiles."""
import sys
from collections import defaultdict

import numpy as np
import trimesh

rows = defaultdict(lambda: [0.0, 0.0, 0.0, 0])
for path in sys.argv[1:]:
    scene = trimesh.load(path, force="scene", process=False)
    for name, geom in scene.geometry.items():
        uv = getattr(geom.visual, "uv", None)
        if uv is None or not len(uv):
            continue
        mat = getattr(geom.visual.material, "name", name)
        uv = np.asarray(uv, np.float64)
        err = np.abs(uv.astype(np.float16).astype(np.float64) - uv)
        err[~np.isfinite(err)] = np.inf
        r = rows[mat]
        r[0] = max(r[0], float(np.abs(uv[:, 0]).max()))
        r[1] = max(r[1], float(np.abs(uv[:, 1]).max()))
        r[2] = max(r[2], float(err.max()))
        r[3] += len(uv)
for mat, (u, v, e, n) in sorted(rows.items()):
    print(f"{mat:28s} |u|max {u:10.1f}  |v|max {v:10.1f}  f16 err {e:8.4f} tiles  ({n} verts)")
