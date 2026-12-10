"""The world's ground colour from above (COLOR_0 x the grass mean), regions and 600 m of countryside round them.
usage: python -I mosaic.py <repo> <out.png> [m per px]"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

root, out = Path(sys.argv[1]), Path(sys.argv[2])
step = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import ground, photos, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

regions = [Region.load(r) for r in json.loads((root / "world.json").read_text())["regions"]]
w = min(r.min_e for r in regions) - 600
s = min(r.min_n for r in regions) - 600
e = max(r.max_e for r in regions) + 600
n = max(r.max_n for r in regions) + 600
E, N = np.meshgrid(np.arange(w, e, step), np.arange(n, s, -step))
c = ground.countryside(E.ravel(), N.ravel(), 50.0).astype(float)
for r in regions:
    m = (E.ravel() >= r.min_e) & (E.ravel() < r.max_e) & (N.ravel() >= r.min_n) & (N.ravel() < r.max_n)
    g = ground.for_region(r, sources.fetch_osm(r))
    c[m] = g.colours(E.ravel()[m], N.ravel()[m])
mean = photos._srgb_to_linear(np.array(photos.GRASS_MEAN) / 255)
img = photos._linear_to_srgb(c[:, :3] / 255 * mean) * 255
Image.fromarray(img.reshape(*E.shape, 3).astype(np.uint8)).save(out)
print(E.shape)
