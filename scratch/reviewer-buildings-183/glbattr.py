"""Which accessors of two glbs (same layout) differ, and for vertex attributes, at which vertices (BNG, from POSITION).

usage: python -I glbattr.py <A glb> <B glb> <origin e> <origin n>
"""
import json
import struct
import sys

import numpy as np

COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NUM = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load(path):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + n])
    off = 20 + n
    blen = struct.unpack_from("<I", raw, off)[0]
    return doc, raw[off + 8:off + 8 + blen]


def acc(doc, buf, i):
    a = doc["accessors"][i]
    bv = doc["bufferViews"][a["bufferView"]]
    dt, k = COMP[a["componentType"]], NUM[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride")
    if stride and stride != np.dtype(dt).itemsize * k:
        rows = np.frombuffer(buf, np.uint8, count=stride * a["count"], offset=start).reshape(a["count"], stride)
        return rows[:, :np.dtype(dt).itemsize * k].copy().view(dt).reshape(a["count"], k)
    return np.frombuffer(buf, dt, count=a["count"] * k, offset=start).reshape(a["count"], k)


(da, ba), (db, bb) = load(sys.argv[1]), load(sys.argv[2])
oe, on = float(sys.argv[3]), float(sys.argv[4])
for mi, (ma, mb) in enumerate(zip(da["meshes"], db["meshes"])):
    for pi, (pa, pb) in enumerate(zip(ma["primitives"], mb["primitives"])):
        pos = acc(da, ba, pa["attributes"]["POSITION"])
        for name in sorted(set(pa["attributes"]) | set(pb["attributes"])):
            if name not in pa["attributes"] or name not in pb["attributes"]:
                print(f"mesh {mi} prim {pi}: {name} only in one")
                continue
            x, y = acc(da, ba, pa["attributes"][name]), acc(db, bb, pb["attributes"][name])
            if x.shape != y.shape:
                print(f"mesh {mi} prim {pi} {name}: shape {x.shape} -> {y.shape}")
                continue
            d = np.any(x != y, axis=1)
            if d.any():
                p = pos[d]
                e, n = p[:, 0] + oe, -p[:, 2] + on
                print(f"mesh {mi} prim {pi} {name}: {int(d.sum())} vertices differ, E {e.min():.1f}..{e.max():.1f} "
                      f"N {n.min():.1f}..{n.max():.1f}; max |change| {float(np.abs(x[d].astype(float) - y[d].astype(float)).max()):.4f}")
        if "indices" in pa:
            ia, ib = acc(da, ba, pa["indices"]), acc(db, bb, pb["indices"])
            if ia.shape != ib.shape or np.any(ia != ib):
                print(f"mesh {mi} prim {pi}: indices differ")
