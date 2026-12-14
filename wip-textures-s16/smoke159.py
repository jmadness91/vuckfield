"""#159 smoke: a synthetic region's terrain with grass, exported; read TEXCOORD_1 back from the glb."""
import json
import struct
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline\tests")
from vuckfield import build, ground, meshes  # noqa: E402
from vuckfield.osm import Way  # noqa: E402
from vuckfield.region import Region  # noqa: E402

print(ground.__file__)
print("shapely", shapely.__version__, shapely.geos_version)


def area(tags, *corners, wid=1):
    pts = [*corners, corners[0]]
    return Way(wid, tags, [(float(x), float(y)) for x, y in pts])


class Flat:
    def sample(self, e, n):
        return 30.0 + 0.01 * np.asarray(e) + 0.02 * np.asarray(n)


r = Region("a", "a", 1000, 1000, 1200, 1200, 1100, 1100, 2.0)
areas = [area({"natural": "wood"}, (1000, 1000), (1100, 1000), (1100, 1100), (1000, 1100), wid=1)]
g = ground.Ground(areas, (r.min_e, r.min_n, r.max_e, r.max_n))
road = shapely.LineString([(1000, 1150), (1200, 1150)]).buffer(3)
m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, Flat()), None, g, road)
print(m.vertex_attributes.keys(), m.vertex_attributes["grass"].dtype, m.vertex_attributes["grass"].shape)
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "t.glb"
    build._export([m], p, "T")
    data = p.read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]
    att = doc["meshes"][0]["primitives"][0]["attributes"]
    print(att)
    a = doc["accessors"][att["TEXCOORD_1"]]
    print(a)
    v = doc["bufferViews"][a["bufferView"]]
    vals = np.frombuffer(blob, np.float32, a["count"] * 2, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 2)
    print("equal to the mesh's:", np.array_equal(vals, m.vertex_attributes["grass"]))
x, y = m.vertices[:, 0] + r.origin_e, -m.vertices[:, 2] + r.origin_n
gr = m.vertex_attributes["grass"]
for e, n in [(1050, 1050), (1150, 1050), (1150, 1150), (1150, 1154), (1150, 1156), (1150, 1170)]:
    k = np.argmin(np.hypot(x - e, y - n))
    print((e, n), gr[k])
t = time.perf_counter()
E, N = np.meshgrid(np.arange(0, 1000, 2.0), np.arange(0, 700, 2.0))
big = shapely.union_all([shapely.LineString([(0, y0), (1000, y0 + 50)]).buffer(4) for y0 in range(0, 700, 20)])
g2 = ground.Ground([], (0, 0, 1000, 700))
t1 = time.perf_counter()
out = g2.grass(E.ravel(), N.ravel(), big)
print(f"{E.size} points: grass {time.perf_counter() - t1:.2f} s (ground {t1 - t:.2f} s), bare share {np.mean(out[:, 0] == 0):.2f}")
