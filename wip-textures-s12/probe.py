"""#100: one building's cap inputs from a capture: its slopes (planes), the creases _creases finds, and each crease's
kind judged on the faces drawn 3 cm either side. usage: python -I probe.py <code root> <capture.pkl> x y (local m)"""
import math
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = args[3] if len(args) > 3 else kw.get("fitted")
O = (region.origin_e, region.origin_n)
P = shapely.Point(float(sys.argv[3]) + O[0], float(sys.argv[4]) + O[1])
hit = [w for w in ways if w.polygon().distance(P) < 0.5]
for way in hit:
    roof = meshes.building_roof(way, surface, fitted)
    print("way", way.id, way.tags.get("building"), "shape", roof.shape, "wings", len(roof.wings),
          [(w.shape, round(w.eave, 2), round(w.rise, 2)) for w in roof.wings])
    _, wings, faces = roofs._local_roof(way.polygon(), roof, O)
    slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [k for _, _, k in faces])
    for i, (s, pl) in enumerate(slopes):
        print(f"  slope {i}: area {s.area:.2f} pitch {math.degrees(math.atan(math.hypot(pl[1], pl[2]))):.1f} "
              f"grad ({pl[1]:.3f}, {pl[2]:.3f}) c {pl[0]:.2f} bounds {np.round(s.bounds, 2).tolist()}")
    cr = roofs._creases(slopes)
    for i, segs in cr.items():
        L = sum(float(np.hypot(*(b - a))) for a, b in segs)
        print(f"  crease slope {i}: {len(segs)} segs, {L:.2f} m:",
              [(np.round(a, 2).tolist(), np.round(b, 2).tolist()) for a, b in segs][:6])
    caps = roofs.ridge_caps(way.polygon(), roof, O)
    print("  caps", len(caps.verts), "verts", len(caps.faces), "faces")
