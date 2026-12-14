"""Main's procedural foliage cards' opaque linear means (the #158 colour targets), and the branch's."""
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import photos, textures  # noqa: E402

src = Path(__file__).with_name("main_textures.py").read_text()
ns = {"np": np, "SIZE": 256}
for fn in ("_leaves", "_needles"):
    m = re.search(rf"^def {fn}\(\).*?(?=^\S)", src, re.S | re.M)
    exec(m.group(0), ns)


def mean(a):
    a = np.asarray(a, np.float64)
    return photos._srgb_to_linear(a[a[..., 3] > 127, :3] / 255).mean(axis=0)


for fn in ("_leaves", "_needles"):
    mm = mean(ns[fn]())
    bb = mean(getattr(textures, fn)())
    print(fn, "main", np.array2string(mm, precision=6), "branch", np.array2string(bb, precision=6),
          "rel", np.array2string(bb / mm - 1, precision=4))
