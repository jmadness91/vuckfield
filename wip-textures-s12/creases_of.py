"""Reviewer #100: dump each named building's crease segments (_creases over _cap_slopes) and crease_length, plus the
drawn faces, through a code root. usage: python -I creases_of.py <code root> <capture.pkl> <out.pkl> id [id ...]"""
import ctypes
import pickle
import sys
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
from vuckfield import meshes, roofs  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
O = (region.origin_e, region.origin_n)
want = {int(x) for x in sys.argv[4:]}
out = {}
for way in ways:
    if want and way.id not in want:
        continue
    roof = meshes.building_roof(way, surface, fitted)
    _, _, faces = roofs._local_roof(way.polygon(), roof, O)
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    cr = roofs._creases(slopes)
    caps = roofs.ridge_caps(way.polygon(), roof, O)
    out[way.id] = dict(roof=roof, faces=[(f, pl, k) for f, pl, k in faces], slopes=slopes,
                       creases={i: [(np.asarray(a), np.asarray(b)) for a, b in s] for i, s in cr.items()},
                       crease_length=roofs.crease_length(way.polygon(), roof), caps=(caps.verts, caps.faces, caps.uv))
pickle.dump(out, open(sys.argv[3], "wb"))
print(len(out), "buildings")
