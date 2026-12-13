"""#100 cameras: for (region, way id) pairs, each building's centroid (BNG), its roof's ridge and eave over its ground,
and its plan size, from the captured building_meshes inputs.
usage: python -I camspots.py <code root> <CAP_DIR> region:way [region:way ...]"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
from vuckfield import meshes  # noqa: E402

cap = Path(sys.argv[2])
for spec in sys.argv[3:]:
    rid, wid = spec.split(":")
    d = pickle.load(open(cap / f"{rid}.pkl", "rb"))
    args, kw = d["args"], d["kwargs"]
    ways, surface = args[0], args[2]
    fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
    way = next(w for w in ways if w.id == int(wid))
    roof = meshes.building_roof(way, surface, fitted)
    p = way.polygon()
    c = p.centroid
    x0, y0, x1, y1 = p.bounds
    print(f"{rid}:{wid} centroid {c.x:.1f},{c.y:.1f} bounds {x1 - x0:.1f} x {y1 - y0:.1f} ground {roof.ground:.2f} "
          f"eave {roof.eave:.2f} ridge {roof.ridge:.2f} shape {roof.shape} wings {len(roof.wings)}")
