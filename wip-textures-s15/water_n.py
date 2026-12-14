"""#156 prototype: a tileable ripple normal map for M_Water, WATER_TILE_M (4 m) a repeat, glTF/OpenGL (+y up the image).
Writes the map and a lit preview (the map shaded by a low sun, tiled 2x2) to judge scale and seams.

    python -I water_n.py <out dir>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
TILE_M, PX = 4.0, 512


def spectral(seed, px, tile_m, lo_m, hi_m, slope_rms):
    """A periodic height field from random phases between wavelengths lo_m..hi_m, amplitude falling as k^-2
    (a ripple spectrum); scaled so its slopes have rms `slope_rms`."""
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(px, d=tile_m / px)  # cycles per metre
    kx, ky = np.meshgrid(k, k)
    kk = np.hypot(kx, ky)
    band = (kk >= 1 / hi_m) & (kk <= 1 / lo_m)
    amp = np.where(band, 1 / np.maximum(kk, 1e-9) ** 2, 0.0)
    spec = amp * np.exp(2j * np.pi * rng.random((px, px)))
    h = np.real(np.fft.ifft2(spec))
    dx = tile_m / px
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * dx)
    gr = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) / (2 * dx)
    s = np.sqrt((gx ** 2 + gr ** 2).mean())
    return h * slope_rms / s


h = spectral(1561, PX, TILE_M, 0.06, 1.0, 0.12)
dx = TILE_M / PX
gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * dx)
gr = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) / (2 * dx)
n = np.stack([-gx, gr, np.ones_like(gx)], axis=-1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
img = np.round((n + 1) / 2 * 255).astype(np.uint8)
Image.fromarray(img).save(out / "T_water_N.png")
sun = np.array([0.6, 0.3, 0.74]); sun /= np.linalg.norm(sun)
lit = np.clip(n @ sun, 0, 1)
spec = np.clip(n @ (sun + [0, 0, 1]) / np.linalg.norm(sun + [0, 0, 1]), 0, 1) ** 60
shade = np.clip(0.15 + 0.5 * lit + 1.5 * spec, 0, 1)
tiled = np.tile(shade, (2, 2))
Image.fromarray((tiled * 255).astype(np.uint8)).save(out / "lit_2x2.png")
print("slope rms", float(np.sqrt((gx ** 2 + gr ** 2).mean())), "max tilt deg", float(np.degrees(np.arccos(n[..., 2].min()))))
print("seam |row0-row-1| vs inner:", float(np.abs(img[0].astype(int) - img[-1]).mean()),
      float(np.abs(np.diff(img.astype(int), axis=0)).mean()))
