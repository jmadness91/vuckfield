"""#159: how two terrain.glbs' materials, images and textures JSON differ, and whether the image bytes are the same.
    python -I matdiff.py <a.glb> <b.glb>"""
import json
import struct
import sys
from pathlib import Path


def load(p):
    data = Path(p).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]
    imgs = []
    for im in doc.get("images", []):
        v = doc["bufferViews"][im["bufferView"]]
        imgs.append(blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
    return doc, imgs


a, ia = load(sys.argv[1])
b, ib = load(sys.argv[2])
for key in ("materials", "textures", "samplers"):
    print(key, "same" if a.get(key) == b.get(key) else f"differ:\n {a.get(key)}\n {b.get(key)}")
print("images json", [(x, y) for x, y in zip(a.get("images", []), b.get("images", [])) if x != y])
print("image bytes same", ia == ib, [len(x) for x in ia])
