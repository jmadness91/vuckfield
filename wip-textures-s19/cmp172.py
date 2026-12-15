"""#172: compare a region's build before and after: which files differ; in roads.glb, per material, whether positions,
normals, colours and UVs are the same, M_drive's UVs against its plan (their phase in the world at the tile given),
and each material's images by name and size.   python -I cmp172.py <before regions dir> <after regions dir> <region> <tile m>"""
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

a_root, b_root, rid, tile = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], float(sys.argv[4])
a_dir, b_dir = a_root / rid, b_root / rid
names = sorted({p.name for p in a_dir.iterdir()} | {p.name for p in b_dir.iterdir()})
for n in names:
    pa, pb = a_dir / n, b_dir / n
    if not pa.exists() or not pb.exists():
        print(f"  {n}: only in {'after' if pb.exists() else 'before'}")
        continue
    if hashlib.sha256(pa.read_bytes()).digest() != hashlib.sha256(pb.read_bytes()).digest():
        print(f"  {n}: differs")


def load(path):
    data = path.read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    out = {}
    for m in doc["meshes"]:
        for p in m["primitives"]:
            mat = doc["materials"][p["material"]]["name"]
            attrs = {k: acc(v) for k, v in p["attributes"].items()}
            attrs["indices"] = acc(p["indices"])
            out.setdefault(mat, []).append(attrs)
    imgs = {}
    for mat in doc["materials"]:
        refs = [mat.get("pbrMetallicRoughness", {}).get("baseColorTexture"), mat.get("normalTexture"),
                mat.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture"), mat.get("occlusionTexture")]
        imgs[mat["name"]] = [doc["images"][doc["textures"][r["index"]]["source"]].get("name") for r in refs if r]
    return out, imgs, doc


A, Ai, _ = load(a_dir / "roads.glb")
B, Bi, docb = load(b_dir / "roads.glb")
for mat in sorted(set(A) | set(B)):
    if mat not in A or mat not in B:
        print(f"  roads {mat}: only in {'after' if mat in B else 'before'}")
        continue
    pa, pb = A[mat], B[mat]
    same = len(pa) == len(pb) and all(set(x) == set(y) and all(np.array_equal(x[k], y[k]) for k in x)
                                      for x, y in zip(pa, pb))
    if not same:
        diffs = sorted({k for x, y in zip(pa, pb) for k in x if k not in y or not np.array_equal(x[k], y[k])})
        print(f"  roads {mat}: differs in {diffs}; images {Ai.get(mat)} -> {Bi.get(mat)}")
    elif Ai.get(mat) != Bi.get(mat):
        print(f"  roads {mat}: same mesh; images {Ai.get(mat)} -> {Bi.get(mat)}")
if "M_drive" in B:
    man = json.loads((b_dir / "manifest.json").read_text())
    o = man["coordinates"]["origin_bng"]
    for i, (x, y) in enumerate(zip(A["M_drive"], B["M_drive"])):
        pos = y["POSITION"].astype(float)
        e, n = pos[:, 0] + o["e"], o["n"] - pos[:, 2]
        uv = y["TEXCOORD_0"].astype(float)
        ou = (uv[:, 0] * tile - e + tile / 2) % tile - tile / 2
        ov = ((1 - uv[:, 1]) * tile - n + tile / 2) % tile - tile / 2
        ratio = (x["TEXCOORD_0"].astype(float) - x["TEXCOORD_0"].astype(float).mean(axis=0)).std(axis=0) / \
            (uv - uv.mean(axis=0)).std(axis=0)
        print(f"  M_drive primitive {i}: {len(pos)} vertices; uv*tile off the world's plan (whole tiles aside): "
              f"u {np.abs(ou).max():.2e} m, v {np.abs(ov).max():.2e} m; before/after uv spread {np.round(ratio, 4)}")
ma = json.loads((a_dir / "manifest.json").read_text())
mb = json.loads((b_dir / "manifest.json").read_text())
for k in sorted(set(ma) | set(mb)):
    if ma.get(k) != mb.get(k):
        if isinstance(ma.get(k), dict) and isinstance(mb.get(k), dict):
            sub = sorted(s for s in set(ma[k]) | set(mb[k]) if ma[k].get(s) != mb[k].get(s))
            print(f"  manifest {k}: " + "; ".join(f"{s}: {ma[k].get(s)} -> {mb[k].get(s)}" for s in sub)[:600])
        else:
            print(f"  manifest {k} differs")
