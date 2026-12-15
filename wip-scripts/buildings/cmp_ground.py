"""The ground as drawn in a cars.place capture (DrawnGround) against the built glbs' (cameras.Scene) at each car's
middle and its four wheel points: where do they differ, and by how much?

usage: python -I cmp_ground.py <checkout> <capture.pkl>
"""
import importlib.util
import pickle
import sys
from pathlib import Path

import numpy as np

checkout, cap = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(checkout / "pipeline"))
from vuckfield import cars  # noqa: E402

spec = importlib.util.spec_from_file_location("cameras", checkout / "unreal" / "Scripts" / "cameras.py")
cameras = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cameras)
scene = cameras.Scene(checkout / "build")
args, kwargs = pickle.load(open(cap, "rb"))
drawn = args[6]
out, _ = cars.place(*args, **kwargs)
for c in out:
    f = np.asarray(c.nose)
    left = np.array([-f[1], f[0]])
    a, b = cars.BODIES[c.body][5:7]
    pts = [np.array([c.e, c.n])] + [np.array([c.e, c.n]) + sa * a * f + sb * b * left for sa in (1, -1) for sb in (1, -1)]
    d = [float(np.asarray(drawn.sample(np.array([p[0]]), np.array([p[1]])))[0]) - scene.ground(*p) for p in pts]
    terr = [float(np.asarray(drawn.ground.sample(np.array([p[0]]), np.array([p[1]])))[0]) - scene.ground(*p)
            for p in pts]
    print(f"{cars.WHERE[c.where]:5s} ({c.e:.1f}, {c.n:.1f}) drawn - glb: " + " ".join(f"{x:+.3f}" for x in d)
          + " | terrain - glb: " + " ".join(f"{x:+.3f}" for x in terr))
