"""Find countryside points in test_ground's fixture whose field t lies mid-way (0.3 .. 0.7)."""
import sys

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import ground  # noqa: E402

E, N = np.meshgrid(np.arange(900.0, 1300.0, 10.0), np.arange(900.0, 1200.0, 10.0))
t = ground.field(E.ravel(), N.ravel()).reshape(E.shape)
print("t range", t.min(), t.max())
ok = (t > 0.3) & (t < 0.7) & ((E >= 1210) | (N < 990))
print([(float(a), float(b), round(float(c), 2)) for a, b, c in zip(E[ok], N[ok], t[ok])][:20])
