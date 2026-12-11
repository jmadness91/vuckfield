"""Try a kind's flatten_m (and paint) values: per value, its tile and an 8 x 8 repeat (as from further off).

usage: python -I flat_try.py <pipeline dir> <cand dir> <sheet.jpg> <kind> <flatten_m[:paint]> [...]"""
import dataclasses
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

photos.TEXTURES_DIR = Path(sys.argv[2])
kind = sys.argv[4]
k0 = photos.KINDS[kind]
rows = []
for spec in sys.argv[5:]:
    f, _, p = spec.partition(":")
    k = dataclasses.replace(k0, flatten_m=float(f), paint=float(p) if p else k0.paint)
    photos.KINDS[kind] = k
    photos.clear_caches()
    tile = textures.FLAT[kind]
    base = photos.wall_tile(kind, tile, tile, 1024, 1024)[0]
    b8 = (np.clip(base, 0, 1) * 255).astype(np.uint8)
    lum = base.mean(axis=2) * 255
    blk = lum.reshape(32, 32, 32, 32).mean(axis=(1, 3))  # 32 px blocks
    label = f"{kind} flatten {k.flatten_m} paint {k.paint}: block sd {blk.std():.1f}"
    print(label, flush=True)
    rows.append((label, Image.fromarray(b8).resize((512, 512), Image.Resampling.LANCZOS),
                 Image.fromarray(np.tile(b8, (8, 8, 1))).resize((768, 768), Image.Resampling.LANCZOS)))
sheet = Image.new("RGB", (512 + 776, len(rows) * 792), (30, 30, 30))
dr = ImageDraw.Draw(sheet)
for i, (label, t, r) in enumerate(rows):
    dr.text((4, i * 792 + 4), label + "  [tile | 8x8]", fill=(255, 255, 255))
    sheet.paste(t, (0, i * 792 + 20))
    sheet.paste(r, (520, i * 792 + 20))
sheet.save(sys.argv[3], quality=85)
