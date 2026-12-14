"""#156 look-first: ripple normal map variants. Each: a periodic height field (random phases, wavelengths lo..hi m,
height amplitude ~ k^-p), slopes scaled to rms `rms`, OpenGL normals (+y up the image; rows run south).
Writes <out>/<name>.png (the map) and <out>/<name>-lit.png (lit by a low sun, 2x2 tiles = 8 m).

    python -I ripples.py <out dir> name:lo:hi:p:rms[:px[:seed]] ...
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

TILE_M = 4.0


def heights(px, lo, hi, p, seed):
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(px, d=TILE_M / px)
    kx, ky = np.meshgrid(k, k)
    kk = np.hypot(kx, ky)
    band = (kk >= 1 / hi) & (kk <= 1 / lo)
    amp = np.where(band, 1 / np.maximum(kk, 1e-9) ** p, 0.0)
    return np.real(np.fft.ifft2(amp * np.exp(2j * np.pi * rng.random((px, px)))))


def normals(h, rms):
    px = h.shape[0]
    d = TILE_M / px
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * d)
    gr = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) / (2 * d)
    s = rms / np.sqrt((gx ** 2 + gr ** 2).mean())
    v = np.stack([-gx * s, gr * s, np.ones_like(gx)], axis=-1)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for spec in sys.argv[2:]:
        name, *vals = spec.split(":")
        lo, hi, p, rms = map(float, vals[:4])
        px = int(vals[4]) if len(vals) > 4 else 512
        seed = int(vals[5]) if len(vals) > 5 else 1561
        n = normals(heights(px, lo, hi, p, seed), rms)
        Image.fromarray(np.round((n + 1) / 2 * 255).astype(np.uint8)).save(out / f"{name}.png")
        sun = np.array([0.6, 0.3, 0.74])
        sun /= np.linalg.norm(sun)
        half = sun + [0, 0, 1]
        half /= np.linalg.norm(half)
        shade = np.clip(0.15 + 0.5 * np.clip(n @ sun, 0, 1) + 1.5 * np.clip(n @ half, 0, 1) ** 60, 0, 1)
        Image.fromarray((np.tile(shade, (2, 2)) * 255).astype(np.uint8)).save(out / f"{name}-lit.png")
        tilt = np.degrees(np.arccos(n[..., 2]))
        print(name, "max tilt", round(float(tilt.max()), 1), "p99", round(float(np.percentile(tilt, 99)), 1))


main()
