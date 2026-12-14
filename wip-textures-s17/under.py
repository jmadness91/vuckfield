"""Reviewer #159: the grass density a ray would read (TEXCOORD_1.u interpolated across the terrain triangle it hits,
as ImpactUVCoords is) at every 0.25 m raster point under a drawn triangle of the other glbs (seen from above), by file
and material group; and over the whole region. The terrain is the region's 2 m grid (its first rows*cols vertices),
split on the SW-NE diagonal as meshes.TerrainSurface.sample.
    python -I under.py <regions dir> <region> [px_m]"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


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
    px = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
    d = root / rid
    man = json.loads((d / "manifest.json").read_text())
    o = man["coordinates"]["origin_bng"]
    reg = json.loads((Path(r"c:\source\vuckfield-textures\regions") / f"{rid}.json").read_text())
    bb = reg.get("bbox_bng") or reg["bbox"]
    w, s, e_, n_ = bb["min_e"], bb["min_n"], bb["max_e"], bb["max_n"]
    sp = reg.get("mesh_spacing_m", 2.0)
    tp, acc = prims(d / "terrain.glb")
    (_, pos, _, att), = tp
    grass = acc(att["TEXCOORD_1"])
    cols, rows = int(round((e_ - w) / sp)) + 1, int(round((n_ - s) / sp)) + 1
    E, N = pos[:rows * cols, 0] + o["e"], -pos[:rows * cols, 2] + o["n"]
    assert np.allclose(E.reshape(rows, cols)[0], w + sp * np.arange(cols), atol=1e-2), "grid layout"
    assert np.allclose(N.reshape(rows, cols)[:, 0], s + sp * np.arange(rows), atol=1e-2), "grid layout"
    U = grass[:rows * cols, 0].astype(np.float64).reshape(rows, cols)
    W, H = int(round((e_ - w) / px)), int(round((n_ - s) / px))
    groups = {}
    for f in sorted(d.glob("*.glb")):
        if f.name == "terrain.glb" or f.name.startswith("tree_"):
            continue
        ps, _ = prims(f)
        for name, P, idx, _ in ps:
            if idx is None:
                continue
            tri = P[idx.reshape(-1, 3)].astype(np.float64)
            xy = np.stack([(tri[..., 0] + o["e"] - w) / px, (n_ - (-tri[..., 2] + o["n"])) / px], -1)  # pixel coords
            a = 0.5 * np.abs((xy[:, 1, 0] - xy[:, 0, 0]) * (xy[:, 2, 1] - xy[:, 0, 1])
                             - (xy[:, 2, 0] - xy[:, 0, 0]) * (xy[:, 1, 1] - xy[:, 0, 1]))
            xy = xy[a * px * px > 1e-3]
            if not len(xy):
                continue
            key = f"{f.stem}:{name}"
            img = Image.new("1", (W, H), 0)
            dr = ImageDraw.Draw(img)
            for t in xy:
                dr.polygon([tuple(p) for p in t], fill=1)
            groups[key] = np.array(img, bool) | groups.get(key, False)
    # the ray's density at every raster point's centre
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    pe, pn = w + (jj + 0.5) * px, n_ - (ii + 0.5) * px
    fx = np.clip((pe - w) / sp, 0, cols - 1.000001)
    fy = np.clip((pn - s) / sp, 0, rows - 1.000001)
    j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
    fx, fy = fx - j, fy - i
    za, zb, zc, zd = U[i, j], U[i, j + 1], U[i + 1, j], U[i + 1, j + 1]
    lower = za + fx * (zb - za) + fy * (zd - zb)
    upper = za + fx * (zd - zc) + fy * (zc - za)
    u = np.where(fx >= fy, lower, upper)
    any_drawn = np.zeros((H, W), bool)
    print(f"{rid}: raster {px} m, {W}x{H}")
    print(f"{'group':48s} {'m2 under':>10s} {'u>0':>7s} {'u>0.1':>7s} {'u>0.25':>7s} {'u>0.5':>7s} {'max':>5s}")
    for key, m in sorted(groups.items()):
        any_drawn |= m
        v = u[m]
        if not len(v):
            continue
        a = px * px
        print(f"{key:48s} {len(v) * a:10.0f} {np.mean(v > 1e-6):7.3f} {np.mean(v > 0.1):7.3f} {np.mean(v > 0.25):7.3f} "
              f"{np.mean(v > 0.5):7.3f} {v.max():5.2f}")
    v = u[any_drawn]
    print(f"{'ALL drawn':48s} {len(v) * px * px:10.0f} {np.mean(v > 1e-6):7.3f} {np.mean(v > 0.1):7.3f} "
          f"{np.mean(v > 0.25):7.3f} {np.mean(v > 0.5):7.3f} {v.max():5.2f}")
    print(f"area under drawn with u>0: {np.sum(v > 1e-6) * px * px:.0f} m2; with u>0.25: {np.sum(v > 0.25) * px * px:.0f} m2")
    # sample places: drawn points with u > 0.4
    k = np.flatnonzero(any_drawn.ravel() & (u.ravel() > 0.4))
    rng = np.random.default_rng(0)
    for q in rng.choice(k, min(6, len(k)), replace=False) if len(k) else []:
        print("  e.g.", round(float(pe.ravel()[q]), 2), round(float(pn.ravel()[q]), 2), "u", round(float(u.ravel()[q]), 3),
              [g for g, m in groups.items() if m.ravel()[q]])
    np.save(Path(sys.argv[0]).with_name(f"u_{rid}.npy"), np.where(any_drawn, u, -1).astype(np.float32))


main()
