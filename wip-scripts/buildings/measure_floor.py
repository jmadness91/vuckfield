"""Measure the floors of a placement (place_cars2.py's json: e, n, nose, body) with a checkout's cars.floor_clear (exact
at the drive faces' corners) on a capture's ground, and an independent 2 cm reading (sample() alone).

usage: python -I measure_floor.py <checkout> <capture.pkl> <placement.json>
"""
import json
import pickle
import sys
from pathlib import Path

checkout, cap, placed = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import cars  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, _ = pickle.load(open(cap, "rb"))
drawn = args[6]
if not hasattr(drawn, "_polys"):
    drawn._tree = drawn._polys = None


class Plain:
    def __init__(self, d):
        self.d = d

    def sample(self, e, n):
        return self.d.sample(e, n)


rows = json.load(open(placed))["cars"]
out = []
for r in rows:
    exact = cars.floor_clear(drawn, (r["e"], r["n"]), r["nose"], r["body"])
    keep, cars.FLOOR_STEP_M = cars.FLOOR_STEP_M, 0.02
    dense = cars.floor_clear(Plain(drawn), (r["e"], r["n"]), r["nose"], r["body"])
    cars.FLOOR_STEP_M = keep
    out.append((cars.WHERE[r["where"]], r["owner"], r["name"], round(r["e"], 2), round(r["n"], 2), round(exact, 4),
                round(dense, 4)))
for w in cars.WHERE:
    sel = [o for o in out if o[0] == w]
    if sel:
        cut = [o for o in sel if o[5] < 0]
        print(w, len(sel), "exact min", min(o[5] for o in sel), "dense min", min(o[6] for o in sel), "in the ground",
              len(cut))
for o in out:
    if o[0] == "drive":
        print(*o)
