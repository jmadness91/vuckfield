"""Make the paved materials (#127 step 2) as the worktree's textures.py makes them, the sets read from <cand dir>
(NOT data/cache/textures), and lay out per material: the base tile, a repeat (as seen from further off), the normal
map and the ORM. Also the procedural ones (VUCKFIELD_PHOTOS=0 in a second process: run again with --procedural).

usage: python -I tiles127b.py <pipeline dir> <cand dir> <out dir> [--procedural]"""
import sys
import time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

cand, out = Path(sys.argv[2]), Path(sys.argv[3])
proc = "--procedural" in sys.argv
out.mkdir(parents=True, exist_ok=True)
photos.TEXTURES_DIR = cand
photos.clear_caches()
textures.clear_caches()
tag = "proc" if proc else "photo"
rows = []
for name in ("footway", "paving", "path", "kerb", "tarmac"):
    if proc:
        import os
        os.environ["VUCKFIELD_PHOTOS"] = "0"
        photos.clear_caches()
        textures.clear_caches()
    t0 = time.time()
    base, nrm, orm = textures.maps(name)
    dt = time.time() - t0
    src = textures.source(name)
    a = np.asarray(base.convert("RGB"), np.float64)
    mean = tuple(int(round(c)) for c in a.reshape(-1, 3).mean(axis=0))
    base.save(out / f"{tag}_{name}_base.png")
    if nrm is not None:
        nrm.save(out / f"{tag}_{name}_normal.png")
        orm.save(out / f"{tag}_{name}_orm.png")
    if name == "kerb":
        rep = Image.fromarray(np.tile(a.astype(np.uint8), (1, 3, 1)))
        tile_px = (1536, 128)
    else:
        rep = Image.fromarray(np.tile(a.astype(np.uint8), (6, 6, 1)))
        tile_px = (512, 512)
    label = f"{name}: {src}, {base.size}, mean {mean}, {dt:.1f} s, tile {textures.SPECS[name].tile_m}"
    print(label, flush=True)
    rows.append((label, base.convert("RGB").resize(tile_px, Image.Resampling.LANCZOS),
                 rep.resize(tile_px, Image.Resampling.LANCZOS)))
W = 1536 + 8 if any(r[1].size[0] > 512 for r in rows) else 1032
y = 0
sheet = Image.new("RGB", (max(1032, 1544), sum(r[1].size[1] * (2 if r[1].size[0] > 512 else 1) + 24 for r in rows)),
                  (30, 30, 30))
dr = ImageDraw.Draw(sheet)
for label, tile, rep in rows:
    dr.text((4, y + 4), label + "   [tile | repeat]", fill=(255, 255, 255))
    y += 20
    if tile.size[0] > 512:  # the kerb: one above the other
        sheet.paste(tile, (0, y))
        sheet.paste(rep, (0, y + tile.size[1] + 4))
        y += 2 * tile.size[1] + 8
    else:
        sheet.paste(tile, (0, y))
        sheet.paste(rep, (520, y))
        y += tile.size[1] + 4
sheet.save(out / f"sheet_{tag}.jpg", quality=88)
print(out / f"sheet_{tag}.jpg")
