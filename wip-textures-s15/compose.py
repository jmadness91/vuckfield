"""Side-by-side of crownview renders: python -I compose.py <out.png> <scene> <label=dir> ..."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

out, scene = Path(sys.argv[1]), sys.argv[2]
tiles = []
for arg in sys.argv[3:]:
    label, d = arg.split("=", 1)
    im = Image.open(Path(d) / f"{scene}.png").convert("RGB")
    canvas = Image.new("RGB", (im.width, im.height + 22), (0, 0, 0))
    canvas.paste(im, (0, 22))
    ImageDraw.Draw(canvas).text((6, 4), f"{label}: {scene}", fill=(255, 255, 255))
    tiles.append(np.asarray(canvas))
Image.fromarray(np.concatenate([np.pad(t, ((0, 0), (0, 4), (0, 0))) for t in tiles], axis=1)).save(out)
print("wrote", out)
