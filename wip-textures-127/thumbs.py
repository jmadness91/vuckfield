"""Download candidate CC0 sets' flat colour previews into <out> (untrusted images: pixels read only) and lay them out
as one labelled contact sheet.

usage: python -I thumbs.py <out dir> <sheet.jpg> <id> [...]   (ph:<asset> or acg:<asset>)"""
import io
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw

out, sheet, ids = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
out.mkdir(parents=True, exist_ok=True)
AGENT = {"User-Agent": "vuckfield-pipeline/1.0 (catalogue)"}
tiles = []
for i in ids:
    src, asset = i.split(":", 1)
    f = out / f"{src}-{asset}.jpg"
    if not f.exists():
        url = (f"https://cdn.polyhaven.com/asset_img/thumbs/{asset}.png?width=384&height=384" if src == "ph" else
               f"https://acg-media.struffelproductions.com/file/ambientCG-Web/media/thumbnail/512-JPG-242424/{asset}.jpg")
        r = requests.get(url, headers=AGENT, timeout=60)
        if r.status_code != 200 or len(r.content) > 20_000_000:
            print("failed", i, r.status_code)
            continue
        Image.open(io.BytesIO(r.content)).convert("RGB").resize((384, 384)).save(f, quality=90)
    tiles.append((i, Image.open(f).convert("RGB")))
cols = 4
rows = (len(tiles) + cols - 1) // cols
img = Image.new("RGB", (cols * 384, rows * 404), (36, 36, 36))
d = ImageDraw.Draw(img)
for k, (name, t) in enumerate(tiles):
    x, y = (k % cols) * 384, (k // cols) * 404
    img.paste(t, (x, y + 20))
    mean = tuple(int(c) for c in t.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)))
    d.text((x + 4, y + 4), f"{name} mean {mean}", fill=(255, 255, 255))
img.save(sheet, quality=88)
print(sheet, img.size)
