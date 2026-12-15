"""A labelled contact sheet of images, 3 across.   python -I sheet.py <out.png> <image>..."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

paths = [Path(p) for p in sys.argv[2:]]
ims = [Image.open(p).convert("RGB").resize((384, 384)) for p in paths]
cols = 3
rows = (len(ims) + cols - 1) // cols
out = Image.new("RGB", (cols * 384, rows * 404), "white")
d = ImageDraw.Draw(out)
for i, (p, im) in enumerate(zip(paths, ims)):
    x, y = (i % cols) * 384, (i // cols) * 404
    out.paste(im, (x, y + 20))
    d.text((x + 4, y + 4), p.stem, fill="black")
out.save(sys.argv[1])
