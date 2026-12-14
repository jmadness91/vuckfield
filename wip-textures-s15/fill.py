"""Crown size and density in crownview renders: opaque pixels (as opacity.py: not sky, not the ground), the crown's
row-filled area (each row from its leftmost to its rightmost opaque pixel), and fill = opaque / row-filled (how much
sky shows inside the outline: 1 is a solid blob).

    python -I fill.py <cv dir> <label> ...
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

cv = Path(sys.argv[1])
labels = sys.argv[2:]
scenes = ["under-large-tall", "medium-squat-10m", "medium-squat-20m", "medium-squat-40m", "small-tall-10m",
          "large-squat-30m"]
print("scene".ljust(20), *(f"{l}: px/main fill".rjust(22) for l in labels))
for sc in scenes:
    row, base = [], None
    for l in labels:
        a = np.asarray(Image.open(cv / l / f"{sc}.png").convert("RGB"), float)
        sky = (a[..., 2] > a[..., 1] + 8) & (a[..., 2] > 120)
        g = np.all(np.abs(a - a[-1:, :1]) < 3, axis=-1)
        ground = g if a[-1, 0, 1] > a[-1, 0, 2] else np.zeros_like(sky)
        k = ~sky & ~ground
        filled = 0
        for r in k:
            x = np.nonzero(r)[0]
            if len(x):
                filled += x[-1] - x[0] + 1
        n = k.sum()
        base = base or n
        row.append(f"{n / base:.2f} {n / max(filled, 1):.2f}".rjust(22))
    print(sc.ljust(20), *row)
