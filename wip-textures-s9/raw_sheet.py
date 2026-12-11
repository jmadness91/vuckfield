"""A contact sheet of raw sets: each set's colour map whole (downsized to 512) and a 512 px 1:1 crop of its middle,
with its mean sRGB colour and size in pixels.

usage: python -I raw_sheet.py <sheet.jpg> <set dir> [...]"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

rows = []
for d in map(Path, sys.argv[2:]):
    f = next(p for p in d.iterdir() if "Color" in p.name or "_diff_" in p.name)
    im = Image.open(f).convert("RGB")
    a = np.asarray(im)
    h, w = a.shape[:2]
    whole = im.resize((512, 512), Image.Resampling.LANCZOS)
    crop = im.crop((w // 2 - 256, h // 2 - 256, w // 2 + 256, h // 2 + 256))
    rows.append((f"{d.name} {w}x{h} mean {tuple(int(c) for c in a.reshape(-1, 3).mean(axis=0))}", [whole, crop]))
    print(rows[-1][0])
img = Image.new("RGB", (1024, len(rows) * 532), (30, 30, 30))
dr = ImageDraw.Draw(img)
for i, (label, ims) in enumerate(rows):
    for j, im in enumerate(ims):
        img.paste(im, (j * 512, i * 532 + 20))
    dr.text((4, i * 532 + 4), label + "   [whole | 1:1 middle]", fill=(255, 255, 255))
img.save(sys.argv[1], quality=88)
