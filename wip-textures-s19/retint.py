"""#172 look: copy a built region's folder and re-tint one material's base colour image in its roads.glb, its mean
pulled in linear light to a target sRGB (as photos.wall_tile pulls a Kind's colour), so a render shows the tint
without a rebuild.   python -I retint.py <build dir> <region> <out build dir> <image name> <r> <g> <b>"""
import io
import json
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

src, region, out, name = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]
target = np.array([float(x) for x in sys.argv[5:8]]) / 255
d_in, d_out = src / "regions" / region, out / "regions" / region
if d_out.exists():
    shutil.rmtree(d_out)
shutil.copytree(d_in, d_out)  # copies, never links


def to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)


path = d_out / "roads.glb"
data = path.read_bytes()
jl = struct.unpack("<I", data[12:16])[0]
doc = json.loads(data[20:20 + jl])
bl = struct.unpack("<I", data[20 + jl:24 + jl])[0]
blob = bytearray(data[28 + jl:28 + jl + bl])
(img_i,) = [i for i, im in enumerate(doc["images"]) if im.get("name") == name]
im = doc["images"][img_i]
bv = doc["bufferViews"][im["bufferView"]]
raw = bytes(blob[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]])
a = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), np.float64) / 255
lin = to_lin(a)
gain = to_lin(target) / lin.reshape(-1, 3).mean(axis=0)
b = np.clip(to_srgb(lin * gain), 0, 1)
print(name, "mean sRGB", np.round(a.reshape(-1, 3).mean(axis=0) * 255, 1), "->", np.round(b.reshape(-1, 3).mean(axis=0) * 255, 1))
buf = io.BytesIO()
Image.fromarray(np.round(b * 255).astype(np.uint8)).save(buf, "PNG")
new = buf.getvalue()
while len(blob) % 4:
    blob.append(0)
doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(new)})
im["bufferView"] = len(doc["bufferViews"]) - 1
im["mimeType"] = "image/png"
blob.extend(new)
while len(blob) % 4:
    blob.append(0)
doc["buffers"][0]["byteLength"] = len(blob)
js = json.dumps(doc, separators=(",", ":")).encode()
while len(js) % 4:
    js += b" "
total = 12 + 8 + len(js) + 8 + len(blob)
path.write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<I", len(js)) + b"JSON" + js
                 + struct.pack("<I", len(blob)) + b"BIN\x00" + bytes(blob))
print("wrote", path)
