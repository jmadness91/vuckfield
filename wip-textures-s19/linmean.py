"""An image's mean in linear light, given back as sRGB 0..255 (the mean wall_tile's Kind.colour pulls to), beside its
plain sRGB mean.   python -I linmean.py <image>..."""
import sys

import numpy as np
from PIL import Image


def to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


for p in sys.argv[1:]:
    a = np.asarray(Image.open(p).convert("RGB"), np.float64) / 255
    print(p.rsplit("/", 1)[-1], "sRGB mean", np.round(a.reshape(-1, 3).mean(axis=0) * 255, 1),
          "linear mean as sRGB", np.round(to_srgb(to_lin(a).reshape(-1, 3).mean(axis=0)) * 255, 1))
