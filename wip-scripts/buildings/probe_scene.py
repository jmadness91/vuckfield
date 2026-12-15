"""Bodies of the drive cars in test_cars' flat scene (37 degrees, two cars wanted a house). usage: probe_scene.py <pipeline>"""
import sys

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import test_cars as t  # noqa: E402
from vuckfield import cars  # noqa: E402

flat, stats, *_ = t._scene(37.0, {wid: 2 for wid in t.HOUSES})
for c in flat:
    if cars.WHERE[c.where] == "drive":
        print(c.owner, c.body, cars.BODIES[c.body][0], round(c.e, 2), round(c.n, 2))
print(stats["placed"], stats["kerb_unplaced"])
