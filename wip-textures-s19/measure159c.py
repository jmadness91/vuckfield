"""#159 D159.2: the grass channel of two builds of a region (paved_near's bare set against drawn_near's): vertices bare
in the first and grown in the second (and the reverse), as m2 of ground (a vertex is a grid cell's worth), and the
bare share of each.   python -I measure159c.py <before build/regions> <after build/regions> <region>..."""
import json
import struct
import sys
from pathlib import Path

import numpy as np


def grass(path):
    data = Path(path).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        k = {"VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, np.float32, a["count"] * k, off).reshape(-1, k)
    (p,) = [p for m in doc["meshes"] for p in m["primitives"]]
    return acc(p["attributes"]["POSITION"]), acc(p["attributes"]["TEXCOORD_1"])


a_root, b_root = Path(sys.argv[1]), Path(sys.argv[2])
for rid in sys.argv[3:]:
    pa, ga = grass(a_root / rid / "terrain.glb")
    pb, gb = grass(b_root / rid / "terrain.glb")
    assert np.array_equal(pa, pb)
    cell = float(np.median(np.diff(np.unique(np.round(pa[:, 0], 3)))))
    grown = (ga[:, 0] == 0) & (gb[:, 0] > 0)
    lost = (ga[:, 0] > 0) & (gb[:, 0] == 0)
    other = ~grown & ~lost & (np.abs(ga - gb).max(axis=1) > 0)
    print(f"{rid}: cell {cell:.2f} m; grown {grown.sum()} vertices ({grown.sum() * cell * cell:.0f} m2), "
          f"lost {lost.sum()}, other changes {other.sum()}; bare {(ga[:, 0] == 0).mean():.4f} -> "
          f"{(gb[:, 0] == 0).mean():.4f}")
