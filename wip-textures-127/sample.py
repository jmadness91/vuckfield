"""Mean sRGB, relative luminance and red/green of boxes in images (read only).

usage: python -I sample.py <image> <label>=<x0>,<y0>,<x1>,<y1> [...]"""
import sys

import numpy as np
from PIL import Image

im = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float64)
for spec in sys.argv[2:]:
    label, box = spec.split("=")
    x0, y0, x1, y1 = map(int, box.split(","))
    px = im[y0:y1, x0:x1].reshape(-1, 3)
    m = px.mean(axis=0)
    lin = np.where(m / 255 <= 0.04045, m / 255 / 12.92, ((m / 255 + 0.055) / 1.055) ** 2.4)
    lum = lin @ [0.2126, 0.7152, 0.0722]
    print(f"{label:24s} sRGB ({m[0]:.0f}, {m[1]:.0f}, {m[2]:.0f})  luminance {lum:.3f}  R/G {m[0] / m[1]:.2f}")
