"""#159: a region's build against the baseline: which files differ; for terrain.glb, whether everything but TEXCOORD_1
is the same (each accessor's bytes), and the manifest's differences.   python -I cmp159.py <baseline regions> <region>"""
import json
import struct
import sys
from pathlib import Path

NEW = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(r"c:\source\vuckfield-textures\build\regions")


def parts(path):
    data = path.read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]
    out = {}
    for mi, mesh in enumerate(doc["meshes"]):
        for pi, p in enumerate(mesh["primitives"]):
            for k, i in {**p["attributes"], "indices": p.get("indices")}.items():
                if i is None:
                    continue
                a = doc["accessors"][i]
                v = doc["bufferViews"][a["bufferView"]]
                off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
                out[(mi, pi, k)] = blob[off:off + v["byteLength"] - a.get("byteOffset", 0)]
    mats = json.dumps(doc.get("materials")), json.dumps(doc.get("images")), json.dumps(doc.get("textures"))
    return out, mats


def flat(d, pre=""):
    for k, v in d.items():
        if isinstance(v, dict):
            yield from flat(v, f"{pre}{k}.")
        else:
            yield f"{pre}{k}", v


base, rid = Path(sys.argv[1]), sys.argv[2]
a, b = base / rid, NEW / rid
names = sorted({p.name for p in a.iterdir()} | {p.name for p in b.iterdir()})
for n in names:
    pa, pb = a / n, b / n
    if not pa.exists() or not pb.exists():
        print("only in", "new" if pb.exists() else "base", n)
    elif pa.is_file() and pa.read_bytes() != pb.read_bytes():
        print("differs", n)
ta, ma = parts(a / "terrain.glb")
tb, mb = parts(b / "terrain.glb")
print("terrain: accessors only in new", sorted(set(tb) - set(ta)), "only in base", sorted(set(ta) - set(tb)))
print("terrain: shared accessors differing", [k for k in ta if k in tb and ta[k] != tb[k]], "materials same", ma == mb)
ja, jb = (dict(flat(json.loads((x / "manifest.json").read_text()))) for x in (a, b))
print("manifest:", {k: (ja.get(k), jb.get(k)) for k in sorted(set(ja) | set(jb)) if ja.get(k) != jb.get(k)})
