"""Print a building's footprint and roof as test-fixture code (as the #123 tests embed them), and its open cap edges
under the code root. usage: python -I fixture.py <code root> <capture.pkl> <way id>"""
import pickle
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
from vuckfield import meshes  # noqa: E402

d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
way = next(w for w in ways if w.id == int(sys.argv[3]))
roof = meshes.building_roof(way, surface, fitted)
print("origin", (region.origin_e, region.origin_n))
print("footprint = Polygon(", [tuple(map(float, c)) for c in way.polygon().exterior.coords][:-1], ")")
print("interiors", len(way.polygon().interiors))
print(f"roofs.Roof({roof.shape!r}, {roof.ground!r}, {roof.eave!r}, {roof.rise!r}, {roof.source!r}, (")
for w in roof.wings:
    f = w.frame
    print(f"    roofs.Wing(roofs.Frame({f.cx!r}, {f.cy!r}, {f.ux!r}, {f.uy!r}, {f.hl!r}, {f.hw!r}), {w.shape!r}, "
          f"{w.eave!r}, {w.rise!r}{', shared=True' if getattr(w, 'shared', False) else ''}),")
print("))")
print({k: getattr(roof, k) for k in roof.__dataclass_fields__ if k not in ("wings",)})
