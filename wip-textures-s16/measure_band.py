"""#156: per-mode slope power at the band's ends against the 8-bit rounding's noise outside it."""
import sys

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import textures  # noqa: E402

n = np.asarray(textures.maps("water")[1], float) / 255 * 2 - 1
ge, gs = -n[..., 0] / n[..., 2], n[..., 1] / n[..., 2]
s2 = np.abs(np.fft.fft2(ge)) ** 2 + np.abs(np.fft.fft2(gs)) ** 2
k = np.fft.fftfreq(512, d=4 / 512)
kk = np.hypot(*np.meshgrid(k, k))
for lo, hi in ((0.7, 0.8), (0.95, 1.05), (9.7, 10.01), (10.01, 10.6), (0.1, 0.7), (20, 64)):
    m = (kk >= lo) & (kk < hi)
    print(f"k {lo}-{hi}: modes {m.sum()}, power per mode median {np.median(s2[m]):.3g} max {s2[m].max():.3g}")
out = (kk > 10.01) | (kk < 0.74)
print("noise max outside the band", s2[out].max(), "in-band min", s2[(kk >= 0.74) & (kk <= 10.01)].min())
thr = 100 * s2[out & (kk > 0)].max()
strong = s2 > thr
print("strong k range", kk[strong].min(), kk[strong].max(), "with threshold", thr)
