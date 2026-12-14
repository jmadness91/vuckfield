"""#159: in a built region, terrain vertices with grass (u > 0) under any drawn triangle of the other glbs, by file and
material; and the grass's statistics.   python -I measure159.py <build regions dir> <region>"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh


def prims(path):
    data = Path(path).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5121: np.uint8, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    out = []
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            name = doc["materials"][p["material"]]["name"] if "material" in p else ""
            out.append((name, acc(p["attributes"]["POSITION"]), acc(p["indices"]).ravel() if "indices" in p else None,
                        p["attributes"]))
    return out, acc


def main():
    root, rid = Path(sys.argv[1]), sys.argv[2]
    d = root / rid
    man = json.loads((d / "manifest.json").read_text())
    o = man["coordinates"]["origin_bng"]
    tp, acc = prims(d / "terrain.glb")
    (_, pos, _, att), = tp
    grass = acc(att["TEXCOORD_1"])
    e, n = pos[:, 0] + o["e"], -pos[:, 2] + o["n"]
    print(rid, "terrain grass", man["files"]["terrain"].get("grass"), f"{len(grass)} vertices, bare {np.mean(grass[:, 0] == 0):.3f}")
    pts = shapely.points(e, n)
    for f in sorted(d.glob("*.glb")):
        if f.name in ("terrain.glb",):
            continue
        ps, _ = prims(f)
        for name, P, idx, _ in ps:
            if idx is None:
                continue
            tri = P[idx.reshape(-1, 3)].astype(np.float64)
            xy = np.stack([tri[..., 0] + o["e"], -tri[..., 2] + o["n"]], -1)  # (t, 3, 2)
            a = 0.5 * np.abs((xy[:, 1, 0] - xy[:, 0, 0]) * (xy[:, 2, 1] - xy[:, 0, 1])
                             - (xy[:, 2, 0] - xy[:, 0, 0]) * (xy[:, 1, 1] - xy[:, 0, 1]))
            xy = xy[a > 1e-3]
            if not len(xy):
                continue
            polys = shapely.polygons(np.concatenate([xy, xy[:, :1]], axis=1))
            tree = shapely.STRtree(polys)
            hit = np.unique(tree.query(pts, predicate="intersects")[0])
            green = hit[grass[hit, 0] > 0]
            if len(hit):
                ex = [(round(float(e[k]), 1), round(float(n[k]), 1)) for k in green[:3]]
                print(f"  {f.name:28s} {name:24s} under {len(hit):7d}, with grass {len(green):6d} {ex}")


main()
