"""What each region's glbs draw within R m of a point (BNG), by file and material, and its terrain's grass there.
    python -I near.py <regions dir> <e> <n> <r> <region>..."""
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, str(Path(__file__).parent))
from vuckfield.region import Region  # noqa: E402
from look159 import read  # noqa: E402

root, e0, n0, rad = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
p = shapely.Point(e0, n0).buffer(rad)
for rid in sys.argv[5:]:
    r = Region.load(rid)
    d = root / rid
    pos, g, _ = read(d / "terrain.glb")
    e, n = pos[:, 0] + r.origin_e, -pos[:, 2] + r.origin_n
    k = np.flatnonzero((np.abs(e - e0) <= rad) & (np.abs(n - n0) <= rad))
    print(f"== {rid}: terrain vertices within {rad} m:")
    for i in k[np.lexsort((e[k], n[k]))]:
        print(f"   {e[i]:.1f},{n[i]:.1f} u={g[i, 0]:.3f} v={g[i, 1]:.3f}")
    for f in sorted(d.glob("*.glb")):
        if f.name == "terrain.glb" or f.name.startswith("tree_"):
            continue
        for m in trimesh.load(f, force="scene", process=False).dump():
            t = m.vertices[m.faces][..., [0, 2]] * [1, -1] + [r.origin_e, r.origin_n]
            polys = shapely.polygons(np.concatenate([t, t[:, :1]], axis=1))
            hit = shapely.intersects(polys, p)
            if hit.any():
                name = m.visual.material.name if hasattr(m.visual, "material") else ""
                b = shapely.union_all(polys[hit]).bounds
                print(f"   {f.name}:{name} {int(hit.sum())} triangles, bounds {[round(x, 1) for x in b]}")
