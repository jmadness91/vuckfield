"""Crop and enlarge part of an image (nearest).   python -I crop.py <in> <out> <x0> <y0> <x1> <y1> <scale>"""
import sys

from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
x0, y0, x1, y1, k = (int(v) for v in sys.argv[3:8])
im = Image.open(src).crop((x0, y0, x1, y1))
im.resize((im.width * k, im.height * k), Image.NEAREST).save(dst)
print(im.size, "->", (im.width * k, im.height * k))
