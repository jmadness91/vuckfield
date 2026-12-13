"""Which image or accessor of a glb uses a bufferView, and the decoded pixels of that image in two glbs compared.

usage: python -I glbimg.py <a.glb> <b.glb> <bufferView index>"""
import io
import json
import struct
import sys

import numpy as np
from PIL import Image


def load(path):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    js = json.loads(raw[20:20 + n])
    binary = raw[20 + n + 8:]
    return js, binary


k = int(sys.argv[3])
pix = []
for path in sys.argv[1:3]:
    js, binary = load(path)
    users = [("image", i, im.get("name"), im.get("mimeType")) for i, im in enumerate(js.get("images", []))
             if im.get("bufferView") == k]
    users += [("accessor", i) for i, a in enumerate(js.get("accessors", [])) if a.get("bufferView") == k]
    print(path, users)
    mats = [(m.get("name"), m) for m in js.get("materials", [])]
    for kind, i, *_ in users:
        if kind == "image":
            tex = [t for t, x in enumerate(js["textures"]) if x.get("source") == i]
            print("  textures", tex, "materials", [n for n, m in mats if any(
                f'"index": {t}' in json.dumps(m) for t in tex)])
            bv = js["bufferViews"][k]
            data = binary[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
            pix.append(np.asarray(Image.open(io.BytesIO(data))))
if len(pix) == 2:
    a, b = pix
    print("shape", a.shape, b.shape, "pixels equal:", a.shape == b.shape and bool((a == b).all()))
    if a.shape == b.shape:
        d = np.abs(a.astype(int) - b.astype(int))
        print("max level diff", d.max(), "pixels differing", int((d.max(axis=-1) > 0).sum()) if d.ndim == 3 else int((d > 0).sum()))
