"""T13/T17 survivors: the procedural kerb's joints against its face, shaded and not; the units' tone spread, with the
four tones and with one.

usage: python -I kerb_t13.py   (from pipeline/)"""
import numpy as np

from vuckfield import textures

for shaded in (True, False):
    a = np.clip(textures._kerb(4 * textures.SIZE, textures.SIZE // 4, shaded=shaded)[0], 0, 255).mean(axis=2)
    a = np.flipud(a)  # row 0 the kerb's top
    rows, cols = a.shape
    face = a[int(rows * 0.15):int(rows * 0.3)]
    col = face.mean(axis=0)
    dark = col < 0.8 * np.median(col)
    print("shaded" if shaded else "unshaded", "joint/face", round(col[dark].mean() / col[~dark].mean(), 3),
          "top/face", round(a[:2].mean() / face.mean(), 3))
luma, nrm, occ, d, u = None, None, None, None, None
base, *_ = textures._kerb(*textures.KERB_PX)
luma = np.flipud(base).mean(axis=2)
px_u, px_v = textures.KERB_PX
d = (np.arange(px_v) + 0.5) / px_v * textures.KERB_V_M
u = (np.arange(px_u) + 0.5) / px_u * textures.KERB_UNITS * textures.KERB_UNIT_M
face = (d > textures.KERB_ARRIS_M) & (d < textures.KERB_FACE_M - 0.04)
unit = textures.KERB_UNIT_M
cols = luma[face].mean(axis=0)
dark = cols < 0.75 * np.median(cols)
tones = [luma[face][:, (np.floor(u / unit) == k) & ~dark].mean() for k in range(textures.KERB_UNITS)]
print("tones", np.round(tones, 1), "spread", round(max(tones) - min(tones), 1))
