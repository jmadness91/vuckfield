"""Why does 'ahead not normalised' survive the past-the-nose test? usage: probe_nose.py <pipeline>"""
import inspect
import math
import sys

import numpy as np

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import test_cars as t  # noqa: E402
from vuckfield import cars  # noqa: E402

src = inspect.getsource(cars.floor_clear).replace("ahead /= np.linalg.norm(ahead)", "pass")
ns = dict(vars(cars))
exec(src, ns)
mutant = ns["floor_clear"]

f, plane, c = np.array([1.0, 0.0]), t._Plane(0.3, 0.0), np.array([t.E0 + 5.3, t.N0 + 2.9])
lift = cars.FLOOR_M * math.sqrt(1 + 0.3 ** 2)
for past in (0.06, -0.06):
    apex = c + (2.5 / math.sqrt(1 + 0.3 ** 2) + past) * f
    drawn = t._peak(plane, apex, 0.18, 0.05)
    print("past", past, "faces kept", len(drawn.top), "real", cars.floor_clear(drawn, c, f, 7) - lift,
          "mutant", mutant(drawn, c, f, 7) - lift, "apex height over plane",
          float(drawn.sample(np.array([apex[0]]), np.array([apex[1]]))[0] - plane.sample(apex[0], apex[1])))
