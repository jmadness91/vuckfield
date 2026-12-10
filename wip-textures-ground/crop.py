"""usage: python -I crop.py <in> <out> x0 y0 x1 y1 [scale]"""
import sys

from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
x0, y0, x1, y1 = (int(v) for v in sys.argv[3:7])
scale = float(sys.argv[7]) if len(sys.argv) > 7 else 1.0
im = Image.open(src).convert("RGB").crop((x0, y0, x1, y1))
if scale != 1.0:
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
im.save(dst, quality=92)
