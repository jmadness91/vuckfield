"""Print one building's tags, outline and roof (wings) from a captured building_meshes call.

usage: python -I probe_bld.py <checkout> <bm pkl> <way id> [...]
"""
import pickle
import sys
from pathlib import Path

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
ways, region, surface = args[:3]
fitted = kwargs.get("fitted") or (args[3] if len(args) > 3 else {})
for wid in map(int, sys.argv[3:]):
    way = next(w for w in ways if w.id == wid)
    print("way", wid, way.tags)
    p = way.polygon()
    print(" area %.1f m2, ring:" % p.area)
    for x, y in p.exterior.coords:
        print("   %.2f %.2f" % (x - region.origin_e, y - region.origin_n))
    roof = meshes.building_roof(way, surface, fitted)
    print(" roof", roof.shape, "ground %.2f eave %.2f rise %.2f src %s" % (roof.ground, roof.eave, roof.rise, roof.source))
    for w in roof.wings:
        f = w.frame
        print("  wing", w.shape, "eave %.2f rise %.2f ridge %.2f shared %s | c (%.2f, %.2f) u (%.3f, %.3f) hl %.2f hw %.2f"
              % (w.eave, w.rise, w.ridge, w.shared, f.cx - region.origin_e, f.cy - region.origin_n, f.ux, f.uy, f.hl, f.hw))
