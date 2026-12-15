"""Cars in a built region's cars.json near a BNG point (x_cm east and y_cm south of the region's origin).
   python -I carsnear.py <region dir> <e> <n> <radius m>"""
import json
import sys
from pathlib import Path

import numpy as np

d, e0, n0, r = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
cars = json.loads((d / "cars.json").read_text())
man = json.loads((d / "manifest.json").read_text())
o = man["coordinates"]["origin_bng"]
f = cars["fields"]
for row in cars["cars"]:
    c = dict(zip(f, row))
    e, n = o["e"] + c["x_cm"] / 100, o["n"] - c["y_cm"] / 100
    if np.hypot(e - e0, n - n0) < r:
        print(round(e, 1), round(n, 1), "yaw", c["yaw_deg"], "body", c["body"], "where", c["where"])
