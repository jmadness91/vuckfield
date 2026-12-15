"""Stack pairs (before above after, as render_glb's --pair writes them) side by side, scaled, with their names.

usage: python -I montage.py <out.jpg> <width per pair> pair.jpg [pair.jpg ...]
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

out, w = sys.argv[1], int(sys.argv[2])
ims = [Image.open(p).convert("RGB") for p in sys.argv[3:]]
ims = [im.resize((w, int(im.height * w / im.width))) for im in ims]
h = max(im.height for im in ims)
sheet = Image.new("RGB", (w * len(ims) + 4 * (len(ims) - 1), h + 20), "white")
d = ImageDraw.Draw(sheet)
for i, (im, p) in enumerate(zip(ims, sys.argv[3:])):
    sheet.paste(im, (i * (w + 4), 20))
    d.text((i * (w + 4) + 4, 4), Path(p).stem, fill="black")
sheet.save(out, quality=88)
