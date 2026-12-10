"""Make each candidate's tarmac tile as photos.wall_tile would (sets read from the scratchpad, not data/cache) and lay
out, per candidate: a 1:1 crop of the raw photograph, the made tile, and the tile repeated 6 x 6 (as seen from about
30 m). One sheet per call.

usage: python -I tiles_cand.py <pipeline dir> <cand dir> <sheet.jpg> <flatten_m> <set id>=<size_m> [...]"""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from vuckfield import photos  # noqa: E402

cand, sheet, flatten = Path(sys.argv[2]), Path(sys.argv[3]), float(sys.argv[4])
photos.TEXTURES_DIR = cand
rows = []
for spec in sys.argv[5:]:
    sid, size = spec.split("=")
    size = float(size)
    src, asset = sid.split("-", 1)
    d = cand / sid
    roles = {r for r in photos.ROLES if any(d.glob(f"*{dict(color='Color', normal='NormalGL', roughness='Roughness', ao='AmbientOcclusion')[r]}*")
                                            if src == "ambientcg" else d.glob(f"*_{dict(color='diff', normal='nor_gl', roughness='rough', ao='ao')[r]}_2k.jpg"))}
    import hashlib
    if src == "ambientcg":
        s = photos._acg(asset, {}, ao="ao" in roles)
    else:
        s = photos._ph(asset, {})
    s = photos.PhotoSet(s.id, s.source, s.asset, s.page, s.licence, s.download,
                        tuple((r, f, hashlib.sha256((d / f).read_bytes()).hexdigest()) for r, f, _ in s.files))
    photos.SETS[s.id] = s
    kind = f"cand_{asset}"
    photos.KINDS[kind] = photos.Kind(s.id, None, None, (size, size), (100, 100, 98), 0.9, False, ao=0.5,
                                     flatten_m=flatten)
    photos.clear_caches()
    raw = photos.load(s.id, "color")
    tile_m = size
    base, nrm, rough, occ = photos.wall_tile(kind, tile_m, tile_m, 1024, 1024)
    b8 = (np.clip(base, 0, 1) * 255).astype(np.uint8)
    crop = Image.fromarray((raw[:512, :512] * 255).astype(np.uint8))
    tile = Image.fromarray(b8).resize((512, 512), Image.Resampling.LANCZOS)
    rep = Image.fromarray(np.tile(b8, (6, 6, 1))).resize((512, 512), Image.Resampling.LANCZOS)
    # luminance spread at 3 scales (sRGB 0..255): pixel, 5 cm, 25 cm blocks
    lum = base.mean(axis=2) * 255
    def spread(px):
        k = max(1, int(round(px)))
        h = (lum.shape[0] // k) * k
        blk = lum[:h, :h].reshape(h // k, k, h // k, k).mean(axis=(1, 3))
        return blk.std()
    ppm = 1024 / tile_m
    stats = f"mean {tuple(int(c) for c in b8.reshape(-1, 3).mean(axis=0))} sd px {spread(1):.1f} 5cm {spread(0.05 * ppm):.1f} 25cm {spread(0.25 * ppm):.1f}"
    rows.append((f"{sid} {size} m, raw {raw.shape[1]} px ({raw.shape[1] / size / 1000:.2f} px/mm); {stats}", [crop, tile, rep]))
    print(rows[-1][0])
img = Image.new("RGB", (3 * 512, len(rows) * 532), (30, 30, 30))
dr = ImageDraw.Draw(img)
for i, (label, ims) in enumerate(rows):
    for j, im in enumerate(ims):
        img.paste(im.convert("RGB"), (j * 512, i * 532 + 20))
    dr.text((4, i * 532 + 4), label + "   [raw 1:1 crop | tile | 6x6 repeat]", fill=(255, 255, 255))
img.save(sheet, quality=90)
print(sheet)
