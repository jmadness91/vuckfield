"""Contact sheet of images (untrusted: opened with PIL only). usage: python -I sheet.py <out.jpg> <cell px> <cols> <img>..."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

out, cell, cols, paths = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
rows = (len(paths) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cell, rows * (cell + 18)), (30, 30, 30))
d = ImageDraw.Draw(sheet)
for i, p in enumerate(paths):
    try:
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell, cell))
    except Exception as e:  # noqa: BLE001
        im = Image.new("RGB", (cell, cell), (90, 0, 0))
        print(p, e)
    x, y = (i % cols) * cell, (i // cols) * (cell + 18)
    sheet.paste(im, (x, y + 18))
    d.text((x + 3, y + 3), Path(p).stem, fill=(240, 240, 240))
sheet.save(out, quality=90)
