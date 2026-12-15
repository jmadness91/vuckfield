"""Run cars.place on a capture (cap_cars.py) with a checkout's code; per car: its floor as the code reads it
(cars.floor_clear) and an independent dense reading (every 2 cm over the footprint, the ground read by sample() alone,
no face corners), its tyres' feet as unreal's importer stands them (vuckfield_ue/parked.py of the same checkout).

usage: python -I place_cars2.py <checkout> <capture.pkl> <out.json>
"""
import importlib.util
import json
import pickle
import sys
from pathlib import Path

import numpy as np

checkout, cap, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import cars  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
spec = importlib.util.spec_from_file_location("parked", checkout / "unreal" / "Content" / "Python" / "vuckfield_ue"
                                              / "parked.py")
parked = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parked)

args, kwargs = pickle.load(open(cap, "rb"))
region, drawn = args[0], args[6]
if not hasattr(drawn, "_polys"):  # pickled before DrawnGround kept its faces' polygons
    drawn._tree = drawn._polys = None
car_list, stats = cars.place(*args, **kwargs)
bodies = [{"name": b[0], "length_m": b[1], "width_m": b[2], "height_m": b[3],
           **({"half_wheelbase_m": b[5], "half_track_m": b[6]} if len(b) > 5 else {})} for b in cars.BODIES]
oe, on = region.origin_e, region.origin_n


class Plain:  # the same ground, read by sample() alone
    def __init__(self, d):
        self.d = d

    def sample(self, e, n):
        return self.d.sample(e, n)


def dense(c):
    if hasattr(cars, "FLOOR_STEP_M"):
        keep = cars.FLOOR_STEP_M
        cars.FLOOR_STEP_M = 0.02
        try:
            return cars.floor_clear(Plain(drawn), (c.e, c.n), c.nose, c.body)
        finally:
            cars.FLOOR_STEP_M = keep
    keep = cars.FLOOR_GRID
    _, length, width, *_ = cars.BODIES[c.body]
    cars.FLOOR_GRID = (int(length / 0.02) + 1, int(width / 0.02) + 1)
    try:
        return cars.floor_clear(Plain(drawn), (c.e, c.n), c.nose, c.body)
    finally:
        cars.FLOOR_GRID = keep


def ground(x_cm, y_cm):
    return float(np.asarray(drawn.sample(np.array([oe + x_cm / 100.0]), np.array([on - y_cm / 100.0])), float)[0])


rows = []
for c in car_list:
    r = {"x_cm": round((c.e - oe) * 100, 1), "y_cm": round(-(c.n - on) * 100, 1), "yaw_deg": c.yaw_deg,
         "body": c.body, "where": c.where, "wheels_z_cm": round(c.wheels * 100, 1), "pitch_deg": round(c.pitch, 2),
         "roll_deg": round(c.roll, 2), "ground_z_cm": round(c.ground * 100, 1), "colour": c.colour}
    z, pitch, roll = parked.stance(r)
    rot = parked.rotation(pitch, float(r["yaw_deg"]), roll)
    tyres = []
    for kind, centre, _ in parked.parts(bodies[c.body]):
        if kind == "tyre":
            x, y, h = (a + 100.0 * b for a, b in zip((r["x_cm"], r["y_cm"], z), parked._turn((centre[0], centre[1], 0.0),
                                                                                              rot)))
            tyres.append(h / 100.0 - ground(x, y))
    has = hasattr(cars, "floor_clear")
    rows.append({**r, "e": c.e, "n": c.n, "nose": list(c.nose), "owner": c.owner, "name": cars.BODIES[c.body][0],
                 "tyres": [round(t, 4) for t in tyres],
                 "floor": round(cars.floor_clear(drawn, (c.e, c.n), c.nose, c.body), 4) if has else None,
                 "dense": round(dense(c), 4) if has else None})
json.dump({"stats": stats, "cars": rows}, open(out, "w"), indent=1)
print(json.dumps({k: v for k, v in stats.items() if k != "household_cars"}))
for w in range(3):
    sel = [r for r in rows if r["where"] == w]
    if sel and sel[0]["floor"] is None:
        print(cars.WHERE[w], len(sel), "tyres", min(min(r["tyres"]) for r in sel), max(max(r["tyres"]) for r in sel))
    elif sel:
        print(cars.WHERE[w], len(sel), "floor min", min(r["floor"] for r in sel), "dense min", min(r["dense"] for r in sel),
              "floor-dense max", max(r["dense"] - r["floor"] for r in sel), "min-diff", min(r["dense"] - r["floor"] for r in sel),
              "tyres", min(min(r["tyres"]) for r in sel), max(max(r["tyres"]) for r in sel))
for r in rows:
    if r["where"] == 0:
        print("drive", r["owner"], r["name"], r["e"], r["n"], "floor", r["floor"], "dense", r["dense"])
