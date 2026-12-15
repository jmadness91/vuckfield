"""Run cars.place on a capture (cap_cars.py) with a checkout's code and measure each car as unreal's importer stands it
(vuckfield_ue/parked.py of the same checkout): its tyres' feet and its floor (corners and middle, as unreal's built
test reads it; and a 9 x 5 grid) against the ground as drawn in the capture (DrawnGround: terrain and roads).

usage: python -I place_cars.py <checkout> <capture.pkl> <out.json>
"""
import importlib.util
import json
import math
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
car_list, stats = cars.place(*args, **kwargs)
bodies = [{"name": b[0], "length_m": b[1], "width_m": b[2], "height_m": b[3],
           **({"half_wheelbase_m": b[5], "half_track_m": b[6]} if len(b) > 5 else {})} for b in cars.BODIES]
oe, on = region.origin_e, region.origin_n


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
    box = parked.boxes(r, bodies)[0][:4]
    floors = [h / 100.0 - ground(x, y) for x, y, h in box + [tuple(sum(q[i] for q in box) / 4 for i in range(3))]]
    grid = None
    if hasattr(cars, "floor_clear"):
        grid = cars.floor_clear(drawn, (c.e, c.n), c.nose, c.body)
    rows.append({**r, "owner": c.owner, "name": cars.BODIES[c.body][0], "tyres": [round(t, 4) for t in tyres],
                 "floors": [round(f, 4) for f in floors], "grid": None if grid is None else round(grid, 4)})
json.dump({"stats": stats, "cars": rows}, open(out, "w"), indent=1)
print(json.dumps({k: v for k, v in stats.items() if k != "household_cars"}))
for w, name in enumerate(cars.WHERE):
    sel = [r for r in rows if r["where"] == w]
    if not sel:
        continue
    ty = [t for r in sel for t in r["tyres"]]
    fl = [f for r in sel for f in r["floors"]]
    print(f"{name:5s} {len(sel):2d} cars: tyres {min(ty):+.3f}..{max(ty):+.3f} m, off >2 cm {sum(abs(t) > 0.02 for t in ty)}"
          f", >3 cm {sum(abs(t) > 0.03 for t in ty)} of {len(ty)}; floors lowest {min(fl):+.3f} m, in the ground "
          f"{sum(f < 0 for f in fl)} of {len(fl)}" + (f"; grid lowest {min(r['grid'] for r in sel):+.3f}"
                                                         if sel[0]["grid"] is not None else ""))
for r in rows:
    if r["where"] == 0:
        print(f"  drive {r['owner']} {r['name']:16s} ({r['x_cm']}, {r['y_cm']}) pitch {r['pitch_deg']:+.1f} "
              f"tyres {min(r['tyres']):+.3f}..{max(r['tyres']):+.3f} floors {min(r['floors']):+.3f}"
              + (f" grid {r['grid']:+.3f}" if r["grid"] is not None else ""))
