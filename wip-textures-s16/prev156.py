"""#156 look-first: give a built water.glb a normal map and UVs in world phase (u = (E - E0) / tile, v = (N0 - N) / tile,
world.json's origin), without a rebuild. Writes the new glb.

    python -I prev156.py <src water.glb> <dst water.glb> <normal png> <region manifest.json> [tile_m]
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

src, dst, png, manifest = map(Path, sys.argv[1:5])
tile = float(sys.argv[5]) if len(sys.argv) > 5 else 4.0
E0, N0 = 547400.0, 120750.0
o = json.loads(manifest.read_text())["coordinates"]["origin_bng"]
glb = src.read_bytes()
jl = struct.unpack("<I", glb[12:16])[0]
doc = json.loads(glb[20:20 + jl])
rest = glb[20 + jl:]
bl = struct.unpack("<I", rest[:4])[0]
blob = bytearray(rest[8:8 + bl])


def pad(b, fill=b"\0"):
    return b + fill * (-len(b) % 4)


def add_view(data):
    global blob
    blob = bytearray(pad(bytes(blob)))
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
    blob += data
    return len(doc["bufferViews"]) - 1


def read(acc):
    a = doc["accessors"][acc]
    v = doc["bufferViews"][a["bufferView"]]
    n = {"VEC3": 3, "VEC2": 2}[a["type"]]
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.frombuffer(bytes(blob[start:start + a["count"] * n * 4]), np.float32).reshape(-1, n)


img = Path(png).read_bytes()
doc.setdefault("images", []).append({"bufferView": add_view(img), "mimeType": "image/png", "name": "T_water_N"})
doc.setdefault("textures", []).append({"source": len(doc["images"]) - 1, "name": "T_water_N"})
tex = len(doc["textures"]) - 1
for m in doc["materials"]:
    if m.get("name") == "M_water":
        m["normalTexture"] = {"index": tex}
mat = [m.get("name") for m in doc["materials"]]
nodes_m = {}
for node in doc["nodes"]:
    if "mesh" in node:
        nodes_m[node["mesh"]] = node.get("matrix") or node.get("translation")
for mi, mesh in enumerate(doc["meshes"]):
    for p in mesh["primitives"]:
        if mat[p["material"]] != "M_water":
            continue
        pos = read(p["attributes"]["POSITION"]).astype(np.float64)
        if nodes_m.get(mi) is not None:
            print("note: node transform", nodes_m[mi])
        e = pos[:, 0] + o["e"]
        n = -pos[:, 2] + o["n"]
        uv = np.column_stack([(e - E0) / tile, (N0 - n) / tile])
        uv -= np.round(uv.mean(axis=0))
        doc["accessors"].append({"bufferView": add_view(uv.astype(np.float32).tobytes()), "componentType": 5126,
                                 "count": len(uv), "type": "VEC2", "min": uv.min(0).tolist(), "max": uv.max(0).tolist()})
        p["attributes"]["TEXCOORD_0"] = len(doc["accessors"]) - 1
doc["buffers"][0]["byteLength"] = len(blob)
body = pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")
binary = pad(bytes(blob))
out = (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body) + 8 + len(binary)) + struct.pack("<II", len(body), 0x4E4F534A)
       + body + struct.pack("<II", len(binary), 0x004E4942) + binary)
dst.write_bytes(out)
print("wrote", dst, len(out))
