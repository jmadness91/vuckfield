"""Every seam of the world: terrain vertices on the shared line, their COLOR_0 and UV (mod 1) in both regions.
usage: python -I seams.py <repo>"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield.region import Region  # noqa: E402


def prim(path):
    d = path.read_bytes()
    jl = struct.unpack("<I", d[12:16])[0]
    doc = json.loads(d[20:20 + jl])
    blob = d[20 + jl + 8:]

    def acc(i, dt, k):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    att = doc["meshes"][0]["primitives"][0]["attributes"]
    return acc(att["POSITION"], np.float32, 3), acc(att["COLOR_0"], np.uint8, 4), acc(att["TEXCOORD_0"], np.float32, 2)


ids = json.loads((root / "world.json").read_text())["regions"]
rs = {r: Region.load(r) for r in ids}
data = {}
for rid, r in rs.items():
    p, c, uv = prim(root / "build" / "regions" / rid / "terrain.glb")
    data[rid] = (p[:, 0].astype(float) + r.origin_e, -p[:, 2].astype(float) + r.origin_n, c, uv.astype(float))
for a in rs.values():
    for b in rs.values():
        if a.id >= b.id:
            continue
        line = shapely.box(a.min_e, a.min_n, a.max_e, a.max_n).intersection(shapely.box(b.min_e, b.min_n, b.max_e, b.max_n))
        if line.length < 10 or line.area > 1e-6:
            continue
        sides = []
        for r in (a, b):
            e, n, c, uv = data[r.id]
            on = shapely.contains_xy(line.buffer(1e-3), e, n)
            sides.append({(round(x, 2), round(y, 2)): (cc, u) for x, y, cc, u in zip(e[on], n[on], c[on], uv[on])})
        common = sorted(set(sides[0]) & set(sides[1]))
        dc = np.array([np.abs(sides[0][k][0].astype(int) - sides[1][k][0].astype(int)).max() for k in common])
        du = np.array([np.abs(np.mod(sides[0][k][1] - sides[1][k][1] + 0.5, 1.0) - 0.5).max() for k in common])
        print(f"{a.id:14s}|{b.id:14s} {len(common):5d} vertices; colour diff max {dc.max() if len(dc) else -1}, "
              f">1: {(dc > 1).sum()}; uv diff (mod 1) max {du.max() if len(du) else -1:.2e}")
