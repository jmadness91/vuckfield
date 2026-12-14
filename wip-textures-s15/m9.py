"""Reviewer #158: masked card area (what the GPU shades, overdraw) and opaque leaf area summed over every tree of the
11 regions, main's prototypes vs the new; and instanced crown triangles.

    python -I -B m9.py <build/regions> <baseline region dir> <preview region dir>
"""
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import trees  # noqa: E402


def load(path):
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    rest = data[20 + n:]
    blob = rest[8:8 + struct.unpack("<I", rest[:4])[0]]
    a = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    v = doc["bufferViews"][a["bufferView"]]
    P = np.frombuffer(blob, np.float32, a["count"] * 3, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 4, 3)
    iv = doc["bufferViews"][doc["images"][0]["bufferView"]]
    al = np.asarray(Image.open(io.BytesIO(blob[iv.get("byteOffset", 0):iv.get("byteOffset", 0) + iv["byteLength"]]))
                    .convert("RGBA"))[..., 3]
    return P.astype(float), float((al >= 128).mean())


def area(P, r, h):
    W = P * [r, h, r]
    return float(np.linalg.norm(np.cross(W[:, 1] - W[:, 0], W[:, 3] - W[:, 0]), axis=1).sum())


regions_dir, base_dir, prev_dir = (Path(a) for a in sys.argv[1:4])
base = {int(f.stem.split("_")[-1]): load(f) for f in base_dir.glob("tree_crown_*.glb")}
prev = {int(f.stem.split("_")[-1]): load(f) for f in prev_dir.glob("tree_crown_*.glb")}
tot = {"base": [0.0, 0.0, 0], "new": [0.0, 0.0, 0]}
by_kind = {}
for d in sorted(regions_dir.iterdir()):
    tf = d / "trees.json"
    if not tf.exists():
        continue
    t = json.loads(tf.read_text())
    i = {f: t["fields"].index(f) for f in t["fields"]}
    for row in t["trees"]:
        h, r, old = row[i["height_m"]], row[i["crown_radius_m"]], int(row[i["crown_variant"]])
        new = trees.crown_variant(old >= 3, r, h)
        kind = "conifer" if old >= 3 else "broadleaf"
        for label, protos, k in (("base", base, old), ("new", prev, new)):
            P, share = protos[k]
            a = area(P, r, h)
            tot[label][0] += a
            tot[label][1] += a * share
            tot[label][2] += 2 * len(P)
            bk = by_kind.setdefault((label, kind), [0.0, 0.0, 0])
            bk[0] += a
            bk[1] += a * share
            bk[2] += 2 * len(P)
for label in ("base", "new"):
    a, o, tr = tot[label]
    print(f"{label}: card area {a / 1e6:.2f} km2-eq (x1e6 m2), opaque {o / 1e6:.2f}, instanced triangles {tr}")
    for kind in ("broadleaf", "conifer"):
        a, o, tr = by_kind[(label, kind)]
        print(f"   {kind}: card area {a:.0f} m2, opaque {o:.0f} m2, triangles {tr}")
print("ratios new/main: card area %.2f, opaque %.2f, triangles %.2f" % (
    tot["new"][0] / tot["base"][0], tot["new"][1] / tot["base"][1], tot["new"][2] / tot["base"][2]))
