"""Reviewer #100: _mitred's tiny-segment edge cases, through the change's code."""
import sys
from pathlib import Path

code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
from vuckfield import roofs  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve())


def frame(c):
    t = np.diff(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return np.column_stack([-t[:, 1], t[:, 0]])


def show(name, c):
    c = np.asarray(c, float)
    n = frame(c)
    d = np.full(len(c) - 1, 0.1)
    o = roofs._mitred(c, n, d)
    print(name)
    for i in range(len(c)):
        print("   ", i, np.round(c[i], 4).tolist(), "->", np.round(o[i], 4).tolist(),
              "off", np.round(o[i] - c[i], 4).tolist())
    return o


# a line ending with a tiny segment (turning 90 degrees)
show("ends with a tiny segment", [[0, 0], [5, 0], [5, 0.001]])
# ... the tiny segment turning back sharply (170 degrees)
show("ends with a tiny segment turning back", [[0, 0], [5, 0], [4.999, 0.0002]])
# a line of only tiny segments
show("only tiny segments", [[0, 0], [0.003, 0], [0.003, 0.003]])
# two tiny segments in a row between long ones
show("two tiny in a row", [[0, 0], [5, 5], [5, 5.001], [5.001, 5.002], [0, 10.002]])
# a sharp turn (the clamp) with a tiny segment between: o[s] and o[s+1] must agree
o = show("sharp turn over a tiny segment", [[0, 0], [5, 0], [5, 0.001], [0, 0.3]])
print("   o[1] == o[2]:", np.array_equal(o[1], o[2]), "apart", float(np.linalg.norm(o[1] - o[2])))
