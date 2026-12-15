"""Buildings within R m of one, with their roofs (from a captured building_meshes call).

usage: python -I near.py <checkout> <bm pkl> <way id> [R]
"""
import pickle
import sys
from pathlib import Path

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
ways, region, surface = args[:3]
fitted = args[3] if len(args) > 3 else kwargs.get("fitted", {})
wid = int(sys.argv[3])
R = float(sys.argv[4]) if len(sys.argv) > 4 else 12.0
me = next(w for w in ways if w.id == wid).polygon()
for w in ways:
    p = w.polygon()
    d = p.distance(me)
    if d > R:
        continue
    c = p.centroid
    r = meshes.building_roof(w, surface, fitted)
    print(f"{w.id} d {d:5.2f} centroid ({c.x - region.origin_e:7.2f}, {c.y - region.origin_n:7.2f}) area {p.area:6.1f} "
          f"{w.tags.get('building')} {w.tags.get('addr:housename') or w.tags.get('addr:housenumber', '')} "
          f"{w.tags.get('addr:street', '')} | {r.shape} eave {r.eave:.2f} rise {r.rise:.2f} {r.source} wings "
          + "; ".join(f"{x.shape} {x.eave:.2f}+{x.rise:.2f}" for x in r.wings))
