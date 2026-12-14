"""#158 look-first: the broadleaf card textures as the GPU would show them at distance.

For each LEAVES card: the texture over a sky colour at 512 px, then its mip levels 256/128/64/32 (alpha box-filtered as
mips are, cut at 0.5 as glTF MASK does), each blown up to 256 px nearest, so the shape a card keeps at 10-40 m shows.
Prints coverage and plate measures per level.

    python -I sheet.py <out.png> [worktree]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

out = Path(sys.argv[1])
wt = Path(sys.argv[2] if len(sys.argv) > 2 else r"c:\source\vuckfield-textures")
sys.path.insert(0, str(wt / "pipeline"))
from vuckfield import photos, textures  # noqa: E402

assert Path(textures.__file__).resolve().is_relative_to((wt / "pipeline").resolve()), textures.__file__
photos.TEXTURES_DIR = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s13\sets")
textures.DISK_CACHE = None
import os  # noqa: E402
for _kv in filter(None, os.environ.get("VARIANT", "").split(";")):  # e.g. "textures.CLUMP_TRIES=600"
    _k, _v = _kv.split("=", 1)
    _m, _n = _k.strip().split(".")
    if _m == "textures":
        assert hasattr(textures, _n), _k
        setattr(textures, _n, eval(_v))
        print("variant", _k, "=", _v)
SKY =np.array([110, 150, 200], float)


def over(rgba, size):
    im = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA").resize((size, size), Image.Resampling.BOX)
    a = np.asarray(im, float)
    k = (a[..., 3:] > 127)
    return np.where(k, a[..., :3], SKY).astype(np.uint8)


def mip(rgba, size):
    """Box-filter to `size` (a mip level), cut alpha at 0.5, blow up to 256 nearest."""
    im = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")
    while im.width > size:
        im = im.resize((im.width // 2, im.height // 2), Image.Resampling.BOX)
    a = np.asarray(im, float)
    k = a[..., 3] > 127
    rgb = np.where(k[..., None], a[..., :3], SKY)
    big = Image.fromarray(rgb.astype(np.uint8)).resize((256, 256), Image.Resampling.NEAREST)
    return np.asarray(big), k


def measures(k):
    n = k.shape[0]
    yy, xx = np.mgrid[0:n, 0:n] + 0.5
    r = np.hypot(xx - n / 2, yy - n / 2) / (n / 2)
    inner = r < 0.7
    lab, comps = ndimage.label(k)
    holes, nh = ndimage.label(~k)
    outside = set(np.unique(holes[0])) | set(np.unique(holes[-1])) | set(np.unique(holes[:, 0])) | set(np.unique(holes[:, -1]))
    nholes = len(set(range(1, nh + 1)) - outside)
    perim = (k ^ ndimage.binary_erosion(k)).sum()
    return dict(cover=round(float(k.mean()), 3), inner=round(float(k[inner].mean()), 3), comps=comps, holes=nholes,
                perim_per_area=round(float(perim / max(k.sum(), 1)), 3))


rows = []
for name in ["procedural"] + sorted(textures.LEAVES, key=textures.LEAVES.get):
    a = textures._leaves() if name == "procedural" else textures._foliage(name)
    tiles = [np.asarray(Image.fromarray(over(a, 512)).resize((256, 256), Image.Resampling.LANCZOS))]
    for size in (256, 128, 64, 32):
        img, k = mip(a, size)
        tiles.append(img)
        print(name, textures.LEAVES.get(name), "m", size, "px", measures(k))
    rows.append(np.concatenate([np.pad(t, ((2, 2), (2, 2), (0, 0)), constant_values=255) for t in tiles], axis=1))
    big = over(a, 1024)
    Image.fromarray(big).save(out.with_name(out.stem + f"_{name}.png"))
Image.fromarray(np.concatenate(rows, axis=0)).save(out)
print("wrote", out)
