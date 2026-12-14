"""#159 look: a built terrain.glb's TEXCOORD_1 as images from above (one pixel a 2 m vertex), north up.
    python -I look159.py <build regions dir> <region> <out dir>
density.png: u (white dense, black none); length.png: v (black mown .. white long) where u > 0, blue where bare;
both.png: hue by length, brightness by density, beside the vertex colours (colour.png)."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    data = Path(path).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5121: np.uint8, 5125: np.uint32}[a["componentType"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    p = doc["meshes"][0]["primitives"][0]["attributes"]
    return acc(p["POSITION"]), acc(p["TEXCOORD_1"]), acc(p["COLOR_0"])


def main():
    regions, rid, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    pos, g, col = read(regions / rid / "terrain.glb")
    x, z = pos[:, 0].astype(float), pos[:, 2].astype(float)  # east, south
    j = np.round((x - x.min()) / 2).astype(int)
    i = np.round((z - z.min()) / 2).astype(int)  # rows from the north
    h, w = i.max() + 1, j.max() + 1
    dens = np.zeros((h, w), np.float32)
    leng = np.zeros((h, w), np.float32)
    rgb = np.zeros((h, w, 3), np.uint8)
    dens[i, j], leng[i, j], rgb[i, j] = g[:, 0], g[:, 1], col[:, :3]
    Image.fromarray(np.round(dens * 255).astype(np.uint8)).save(out / f"{rid}-density.png")
    L = np.stack([leng, leng, leng], -1)
    L[dens == 0] = [0.1, 0.2, 0.8]
    Image.fromarray(np.round(L * 255).astype(np.uint8)).save(out / f"{rid}-length.png")
    import colorsys
    hue = np.vectorize(lambda t: colorsys.hsv_to_rgb(0.33 - 0.25 * t, 0.8, 1.0), otypes=[float, float, float])
    r, gg, b = hue(leng)
    both = np.stack([r, gg, b], -1) * dens[..., None]
    Image.fromarray(np.round(both * 255).astype(np.uint8)).save(out / f"{rid}-both.png")
    Image.fromarray(rgb).save(out / f"{rid}-colour.png")
    print(rid, f"{len(g)} vertices; bare {np.mean(g[:, 0] == 0):.3f}; density mean {g[:, 0].mean():.3f}; "
          f"length mean (grassed) {g[g[:, 0] > 0, 1].mean():.3f}; in [0, 1]: {bool(((g >= 0) & (g <= 1)).all())}")


if __name__ == "__main__":
    main()
