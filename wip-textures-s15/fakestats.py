"""The new broadleaf card test's measures with the test's fake leaf sets (pieces, holes at 128 px of 1024; cover),
and with the real sets: how much margin the thresholds have. Runs the fixture by hand."""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from PIL import Image

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline\tests")
import pytest  # noqa: E402,F401
from vuckfield import photos, textures  # noqa: E402
import test_foliage as tf  # noqa: E402


def stats(tag):
    textures.clear_caches()
    for name in sorted(textures.LEAVES):
        a = np.asarray(textures._foliage(name))
        k = tf._mip(a, textures.FOLIAGE_PX // 8)
        print(tag, name, "cover %.3f" % (a[..., 3] > 127).mean(), "pieces, holes", tf._pieces_and_holes(k),
              "64px", tf._pieces_and_holes(tf._mip(a, textures.FOLIAGE_PX // 16)))


tmp = Path(sys.argv[1])
tmp.mkdir(parents=True, exist_ok=True)
real = (photos.TEXTURES_DIR, photos.SETS, dict(photos.KINDS))
sets = {}
for asset, pieces in (("FakeLeaves", tf.BEECH), ("FakeSprays", tf.CYPRESS)):
    d = tmp / f"ambientcg-{asset}"
    d.mkdir(exist_ok=True)
    pins = tf._atlas(d, f"{asset}_2K-JPG", pieces)
    s = photos._acg(asset, pins, roles=photos.LEAF_ROLES)
    sets[s.id] = s
photos.TEXTURES_DIR, photos.SETS = tmp, sets
kinds = dict(photos.KINDS)
kinds["beech"] = photos.Kind("ambientcg-FakeLeaves", None, None, (0.4, 0.4), None, 0.8, False)
kinds["cypress"] = photos.Kind("ambientcg-FakeSprays", None, None, (0.4, 0.4), None, 0.85, False)
photos.KINDS = kinds
textures.DISK_CACHE = None
stats("fake")
photos.TEXTURES_DIR = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s13\sets")
photos.SETS, photos.KINDS = real[1], real[2]
stats("real")
