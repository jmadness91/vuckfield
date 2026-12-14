"""#156: the measures the map's tests will use, on the map and on flipped/transposed/mis-tuned variants."""
import sys

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import textures  # noqa: E402


def decode(a8):
    n = np.asarray(a8, float) / 255 * 2 - 1
    return n


def curl_share(n):
    """The share of the slope field's power that no height field has (0 for a true gradient)."""
    px = n.shape[0]
    d = textures.WATER_TILE_M / px
    dh_de = -n[..., 0] / n[..., 2]
    dh_ds = n[..., 1] / n[..., 2]  # down the rows (south)
    k = np.fft.fftfreq(px, d=d)
    ke, ks = np.meshgrid(k, k)
    P, Q = np.fft.fft2(dh_de), np.fft.fft2(dh_ds)
    band = np.hypot(ke, ks) <= 1 / textures.WATER_RIPPLE_M[0] + 1e-9  # the 8-bit rounding's noise is white: k weighs it
    curl = (ks * P - ke * Q)[band]
    return float((np.abs(curl) ** 2).sum() / ((np.abs(ks * P)[band] ** 2).sum() + (np.abs(ke * Q)[band] ** 2).sum()))


def spectrum(n):
    px = n.shape[0]
    d = textures.WATER_TILE_M / px
    s2 = np.abs(np.fft.fft2(-n[..., 0] / n[..., 2])) ** 2 + np.abs(np.fft.fft2(n[..., 1] / n[..., 2])) ** 2
    k = np.fft.fftfreq(px, d=d)
    kk = np.hypot(*np.meshgrid(k, k))
    lo, hi = textures.WATER_RIPPLE_M
    inband = (kk >= 1 / hi - 1e-9) & (kk <= 1 / lo + 1e-9)
    share = float(s2[inband].sum() / s2[kk > 0].sum())
    # power per annulus vs k: fit log-log over the band
    edges = np.geomspace(1 / hi, 1 / lo, 9)
    mids, pw = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        m = (kk >= a) & (kk < b)
        mids.append(np.sqrt(a * b))
        pw.append(s2[m].sum() / (b - a))
    slope = float(np.polyfit(np.log(mids), np.log(pw), 1)[0])
    rms = float(np.sqrt(((n[..., 0] / n[..., 2]) ** 2 + (n[..., 1] / n[..., 2]) ** 2).mean()))
    return share, slope, rms


a8 = np.asarray(textures.maps("water")[1])
n = decode(a8)
print("map: curl", round(curl_share(n), 4), "band share, power slope, rms", spectrum(n))
g = n.copy(); g[..., 1] *= -1
print("green flipped: curl", round(curl_share(g), 4))
r = n.copy(); r[..., 0] *= -1
print("red flipped: curl", round(curl_share(r), 4))
t = n.transpose(1, 0, 2).copy()
print("transposed: curl", round(curl_share(t), 4))
sw = n[..., [1, 0, 2]].copy()
print("channels swapped: curl", round(curl_share(sw), 4))
fl = n[::-1].copy()
print("rows flipped (image upside down): curl", round(curl_share(fl), 4))
for p in (2.0, 3.0):
    textures.WATER_RIPPLE_POWER = p
    textures.clear_caches()
    print("power", p, spectrum(decode(np.asarray(textures.maps("water")[1]))))
textures.WATER_RIPPLE_POWER = 2.5
textures.WATER_RIPPLE_M = (0.08, 1.0)
textures.clear_caches()
print("band 0.08-1", spectrum(decode(np.asarray(textures.maps("water")[1]))))
