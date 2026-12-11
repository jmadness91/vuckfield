"""The kerb's maps as the world shows them (flipped upright: the kerb's top at the top), magnified: base, normal,
ORM, and the procedural colour. Also a profile of the base's luminance down the face.

usage: python -I kerb_look.py <pipeline dir> <cand dir> <out.png>"""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

photos.TEXTURES_DIR = Path(sys.argv[2])
photos.clear_caches()
textures.clear_caches()
base, nrm, orm = textures._made("kerb")
assert textures.source("kerb") == "drawn", textures.source("kerb")
proc = Image.fromarray(textures._make("kerb").astype(np.uint8))
ims = []
for im in (base, nrm, orm.resize(base.size), proc.resize(base.size)):
    a = np.flipud(np.asarray(im.convert("RGB")))[:, :700]  # upright; the first unit and a bit
    ims.append(Image.fromarray(a).resize((1400, 256), Image.Resampling.NEAREST))
sheet = Image.new("RGB", (1400, 4 * 260), (30, 30, 30))
for i, im in enumerate(ims):
    sheet.paste(im, (0, i * 260))
sheet.save(sys.argv[3])
a = np.flipud(np.asarray(base, np.float64)).mean(axis=2)
rows = a.shape[0]
for r in range(0, rows, 4):
    print(f"{(r + 0.5) / rows * textures.KERB_V_M * 1000:6.1f} mm down: luma {a[r, 50:300].mean():6.1f}")
