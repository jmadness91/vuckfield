"""Opaque crown pixels in crownview renders (green above blue, above the ground line), per checkout and scene.

    python -I opacity.py <cv dir> <label> ...
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

cv = Path(sys.argv[1])
labels = sys.argv[2:]
scenes = ["under-large-tall", "medium-squat-10m", "medium-squat-20m", "medium-squat-40m", "small-tall-10m",
          "large-squat-30m"]
print("scene".ljust(20), *(l.rjust(8) for l in labels))
for sc in scenes:
    row = []
    for l in labels:
        a = np.asarray(Image.open(cv / l / f"{sc}.png").convert("RGB"), float)
        sky = (a[..., 2] > a[..., 1] + 8) & (a[..., 2] > 120)
        ground = np.zeros_like(sky)
        g = np.all(np.abs(a - a[-1:, :1]) < 3, axis=-1)  # the ground's flat colour (bottom-left pixel)
        ground |= g if a[-1, 0, 1] > a[-1, 0, 2] else False
        row.append((~sky & ~ground).sum())
    base = row[0]
    print(sc.ljust(20), *(f"{r / base:8.2f}" for r in row))
