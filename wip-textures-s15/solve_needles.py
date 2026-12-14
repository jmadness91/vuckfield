"""Solve the procedural needle strip's NEEDLE_COLOUR (sRGB) so its opaque linear mean is NEEDLES_MEAN (#158 note 1).
Each channel's mean depends only on that channel's needle value, so bisect the three at once."""
import sys

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import textures  # noqa: E402

target = np.array(textures.NEEDLES_MEAN)


def mean(colour, stored=False):
    textures.NEEDLE_COLOUR = tuple(colour)
    a = textures._needles()
    if stored:
        a = a.astype(np.uint8)  # as _made stores it
    return textures._opaque_mean(a)


lo, hi = np.full(3, 5.0), np.full(3, 90.0)
for _ in range(30):
    mid = (lo + hi) / 2
    m = mean(mid)
    lo = np.where(m < target, mid, lo)
    hi = np.where(m >= target, mid, hi)
best = np.round((lo + hi) / 2, 1)
for c in (np.array([30, 58, 42.0]), best):
    f, s = mean(c), mean(c, stored=True)
    print(c, "float", np.array2string(f, precision=6), np.array2string(f / target - 1, precision=4),
          "stored", np.array2string(s / target - 1, precision=4))
