"""Stack one view's crop from several render folders, labelled.  python -I strip.py <out.jpg> <view> <x0,y0,x1,y1> <dir>..."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

out, view, box = sys.argv[1], sys.argv[2], tuple(int(v) for v in sys.argv[3].split(","))
tiles = []
for d in sys.argv[4:]:
    im = Image.open(Path(d) / f"{view}.png").convert("RGB").crop(box)
    ImageDraw.Draw(im).text((8, 8), Path(d).name, fill=(255, 255, 0))
    tiles.append(im)
w, h = tiles[0].size
sheet = Image.new("RGB", (w, h * len(tiles)))
for i, t in enumerate(tiles):
    sheet.paste(t, (0, i * h))
sheet.save(out, quality=90)
