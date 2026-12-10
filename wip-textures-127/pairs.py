"""Before/after pairs (stacked, labelled, scaled to <width>) of an Unreal check's camera shots, read only.

usage: python -I pairs.py <cameras dir with before/ and after/> <out dir> <width> [ids...]"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

src, out, width = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
ids = sys.argv[4:] or sorted(p.stem for p in (src / "after").glob("*.png"))
out.mkdir(parents=True, exist_ok=True)
for i in ids:
    ims = []
    for side in ("before", "after"):
        im = Image.open(src / side / f"{i}.png").convert("RGB")
        im = im.resize((width, round(im.height * width / im.width)), Image.Resampling.LANCZOS)
        ImageDraw.Draw(im).text((8, 8), f"{side} {i}", fill=(255, 255, 0))
        ims.append(im)
    pair = Image.new("RGB", (width, sum(im.height for im in ims)))
    pair.paste(ims[0], (0, 0))
    pair.paste(ims[1], (0, ims[0].height))
    pair.save(out / f"{i}.jpg", quality=88)
    print(out / f"{i}.jpg")
