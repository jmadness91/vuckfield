"""Reviewer #100: time ridge_caps and crease_length over a captured region's buildings through a code root.
usage: python -I timecaps.py <code root> <capture.pkl>"""
import ctypes
import pickle
import sys
import time
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
from vuckfield import meshes, roofs, textures  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
choices = kw.get("choices") or {}
seen = kw.get("seen") or {}
O = (region.origin_e, region.origin_n)
todo = []
for way in ways:
    roof = meshes.building_roof(way, surface, fitted)
    material = choices[way.id][0] if way.id in choices else meshes.roof_material(way, roof, seen.get(way.id))
    if textures.ridge_of(material) is None:
        continue
    todo.append((way, roof))
t = time.perf_counter()
nf = 0
for way, roof in todo:
    nf += len(roofs.ridge_caps(way.polygon(), roof, O).faces)
t1 = time.perf_counter()
cl = 0.0
for way, roof in todo:
    if roof.shape == "complex":
        cl += roofs.crease_length(way.polygon(), roof)
t2 = time.perf_counter()
print(region.id, len(todo), "buildings; ridge_caps", f"{t1 - t:.1f} s", nf, "faces; crease_length (complex)",
      f"{t2 - t1:.1f} s", round(cl, 2), "m")
