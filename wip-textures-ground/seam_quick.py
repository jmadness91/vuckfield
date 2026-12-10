"""Seam colours straight from ground.for_region (no build): every seam's 2 m points in both regions.
usage: python -I seam_quick.py <repo>"""
import json
import sys
from pathlib import Path

import numpy as np
import shapely

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import ground  # noqa: E402
from vuckfield.region import Region  # noqa: E402

ids = json.loads((root / "world.json").read_text())["regions"]
rs = {r: Region.load(r) for r in ids}
gs = {r: ground.for_region(rs[r]) for r in ids}
bad = 0
for a in rs.values():
    for b in rs.values():
        if a.id >= b.id:
            continue
        line = shapely.box(a.min_e, a.min_n, a.max_e, a.max_n).intersection(shapely.box(b.min_e, b.min_n, b.max_e, b.max_n))
        if line.length < 10 or line.area > 1e-6:
            continue
        (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
        k = int(round(max(abs(x1 - x0), abs(y1 - y0)) / 2)) + 1
        e, n = np.linspace(x0, x1, k), np.linspace(y0, y1, k)
        d = np.abs(gs[a.id].colours(e, n).astype(int) - gs[b.id].colours(e, n).astype(int)).max(axis=1)
        bad += (d > 1).sum()
        print(f"{a.id:14s}|{b.id:14s} {k:4d} points; max diff {d.max()}; >1: {(d > 1).sum()}")
print("total >1:", bad)
