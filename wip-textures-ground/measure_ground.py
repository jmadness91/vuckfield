"""Ground batch measures over built regions: glb sizes before/after, land-cover shares of the drawn terrain's
vertices, COLOR_0 spread. usage: python -I measure_ground.py <repo> <before build dir>"""
import json
import sys
from pathlib import Path

import numpy as np

root, before = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import ground, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

regions = json.loads((root / "world.json").read_text())["regions"]
tot = {"before": 0, "after": 0, "tb": 0, "ta": 0}
shares = np.zeros(4)
for rid in regions:
    r = Region.load(rid)
    a, b = root / "build" / "regions" / rid, before / "regions" / rid
    sa = sum(p.stat().st_size for p in a.glob("*.glb"))
    sb = sum(p.stat().st_size for p in b.glob("*.glb"))
    ta, tb = (a / "terrain.glb").stat().st_size, (b / "terrain.glb").stat().st_size
    tot["after"] += sa; tot["before"] += sb; tot["ta"] += ta; tot["tb"] += tb
    g = ground.for_region(r, sources.fetch_osm(r))
    E, N = np.meshgrid(np.arange(r.min_e, r.max_e + 1, 2.0), np.arange(r.min_n, r.max_n + 1, 2.0))
    s = g.cover_shares(E.ravel(), N.ravel())
    shares += s.sum(axis=0) * 4.0
    m = json.loads((a / "manifest.json").read_text())
    print(f"{rid:14s} terrain {tb / 1e6:6.2f} -> {ta / 1e6:6.2f} MB; all glbs {sb / 1e6:7.1f} -> {sa / 1e6:7.1f} MB; "
          f"shares lawn/wood/scrub/meadow {np.round(s.mean(axis=0) * 100, 1)}; grass {m['textures'].get('grass')}")
print(f"TOTAL terrain {tot['tb'] / 1e6:.1f} -> {tot['ta'] / 1e6:.1f} MB; all glbs {tot['before'] / 1e6:.1f} -> "
      f"{tot['after'] / 1e6:.1f} MB; cover ha lawn/wood/scrub/meadow {np.round(shares / 1e4, 1)}")
