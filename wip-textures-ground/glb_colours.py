"""A built terrain.glb's grid vertex colours as an image (north up), x the grass mean. usage: python -I glb_colours.py <repo> <region> <out>"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

root, rid, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import photos  # noqa: E402
from vuckfield.region import Region  # noqa: E402

r = Region.load(rid)
d = (root / "build" / "regions" / rid / "terrain.glb").read_bytes()
jl = struct.unpack("<I", d[12:16])[0]
doc = json.loads(d[20:20 + jl])
blob = d[20 + jl + 8:]
att = doc["meshes"][0]["primitives"][0]["attributes"]
a = doc["accessors"][att["COLOR_0"]]
v = doc["bufferViews"][a["bufferView"]]
c = np.frombuffer(blob, np.uint8, a["count"] * 4, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 4)
cols = int((r.max_e - r.min_e) / r.mesh_spacing_m) + 1
rows = int((r.max_n - r.min_n) / r.mesh_spacing_m) + 1
g = c[:rows * cols, :3].reshape(rows, cols, 3)[::-1].astype(float) / 255
mean = photos._srgb_to_linear(np.array(photos.GRASS_MEAN) / 255)
Image.fromarray((photos._linear_to_srgb(g * mean) * 255).astype(np.uint8)).save(out)
print(rows, cols, c[:, :3].min(axis=0), c[:, :3].max(axis=0))
