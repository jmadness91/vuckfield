"""Crop the same box from a before and an after png, side by side, enlarged.

usage: python -I crop.py <before.png> <after.png> <out.png> x0 y0 x1 y1 [scale]
"""
import sys

from PIL import Image

a, b, out = sys.argv[1:4]
x0, y0, x1, y1 = map(int, sys.argv[4:8])
k = float(sys.argv[8]) if len(sys.argv) > 8 else 2.0
ims = [Image.open(p).convert("RGB").crop((x0, y0, x1, y1)) for p in (a, b)]
w, h = int((x1 - x0) * k), int((y1 - y0) * k)
ims = [im.resize((w, h), Image.LANCZOS) for im in ims]
sheet = Image.new("RGB", (2 * w + 10, h), (0, 0, 0))
sheet.paste(ims[0], (0, 0))
sheet.paste(ims[1], (w + 10, 0))
sheet.save(out)
print(out, sheet.size)
