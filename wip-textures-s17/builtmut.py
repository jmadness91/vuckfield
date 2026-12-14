"""#159 rework: can the built tests fail? Each runs on a temporary copy of pv's new-town, town-centre and nursery-lane
builds with the grass broken in one terrain.glb; each must fail, the unbroken copy pass.
    python -I builtmut.py      (run with cwd = pv/pipeline)"""
import json
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

PV = Path(__file__).parent / "pv"
sys.path.insert(0, str(PV / "pipeline"))
sys.path.insert(0, str(PV / "pipeline" / "tests"))
import regions  # noqa: E402
import test_ground as T  # noqa: E402
from vuckfield.region import Region  # noqa: E402

SRC = PV / "build" / "regions"
REGIONS = ("new-town", "town-centre", "nursery-lane", "west-park")
EXCUSED = (547448.0, 120700.0)  # new-town's front step's seam vertex (bare in new-town only)
PLAIN = (547600.0, 120700.0)    # a seam vertex of the same pair far from any step


def grass_of(path):
    data = bytearray(path.read_bytes())
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    start = 20 + jl + 8
    att = doc["meshes"][0]["primitives"][0]["attributes"]

    def view(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        return start + v.get("byteOffset", 0) + a.get("byteOffset", 0), a["count"]
    po, k = view(att["POSITION"])
    pos = np.frombuffer(bytes(data[po:po + 12 * k]), np.float32).reshape(k, 3)
    go, _ = view(att["TEXCOORD_1"])
    g = np.frombuffer(bytes(data[go:go + 8 * k]), np.float32).reshape(k, 2).copy()
    return data, pos, g, go


def edit(root, rid, fn):
    path = root / rid / "terrain.glb"
    data, pos, g, go = grass_of(path)
    r = Region.load(rid)
    e, n = pos[:, 0] + r.origin_e, -pos[:, 2] + r.origin_n
    fn(g, e, n)
    data[go:go + g.nbytes] = g.tobytes()
    path.write_bytes(bytes(data))


def at(e, n, p):
    k = np.flatnonzero((np.abs(e - p[0]) < 0.01) & (np.abs(n - p[1]) < 0.01))
    assert len(k) == 1, (p, len(k))
    return k[0]


def run(name, test, args, breaks):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for r in REGIONS:
            shutil.copytree(SRC / r, root / r)
        if breaks:
            breaks(root)
        orig_path, orig_built, orig_def = regions.path, regions.built, T.world.load_definition
        regions.path = lambda rid: root / rid
        regions.built = lambda rid: rid in REGIONS
        T.world.load_definition = lambda *a: {**orig_def(*a), "regions": list(REGIONS)}
        try:
            test(*args)
            print(f"{name}: passed")
        except Exception as e:  # noqa: BLE001
            print(f"{name}: FAILED ({type(e).__name__}: {str(e)[:150]})")
        finally:
            regions.path, regions.built, T.world.load_definition = orig_path, orig_built, orig_def


seams = T.test_seams_share_their_ground_colour_and_grass
reads = T.test_built_terrain_grows_grass_and_the_scatter_reads_none_on_what_is_drawn_over_it


def set_at(p, value):
    def fn(g, e, n):
        g[at(e, n, p)] = value
    return fn


def plain_grassed(g, e, n):  # a plain seam vertex given other grass on one side
    k = at(e, n, PLAIN)
    g[k] = (0.0, 0.0) if g[k, 0] > 0 else (0.5, 0.5)


def bare_cars(g, e, n):  # grass back under nursery-lane's parked cars (the vertices round them only)
    r = Region.load("nursery-lane")
    corners = T._car_corners(SRC / "nursery-lane", r)
    import shapely
    cars = shapely.union_all([shapely.Polygon(c) for c in corners])
    near = shapely.dwithin(cars, shapely.points(e, n), 2.0)
    g[near] = (0.8, 0.4)


run("S0 seams, unbroken", seams, (), None)
run("S1 a plain seam vertex differs", seams, (), lambda r: edit(r, "town-centre", plain_grassed))
run("S2 the excused vertex grassed on its step's side", seams, (), lambda r: edit(r, "new-town", set_at(EXCUSED, (0.5, 0.15))))
run("S3 the excused vertex bare on the other side too, nothing else", seams, (), lambda r: edit(r, "town-centre", set_at(EXCUSED, (0.0, 0.0))))
def wrong_side(root):  # the step's vertex bare on town-centre's side instead of new-town's
    edit(root, "new-town", set_at(EXCUSED, (0.997, 0.15)))
    edit(root, "town-centre", set_at(EXCUSED, (0.0, 0.0)))


run("S4 the zero on the side without the step", seams, (), wrong_side)
across = T.test_built_steps_and_cars_over_a_neighbours_ground_read_almost_no_grass
run("X0 across, unbroken", across, (), None)


def under_step_grassed(root):  # west-park grows half grass under town-centre's step across their seam
    def fn(g, e, n):
        k = np.flatnonzero((np.abs(e - 546900) < 3) & (np.abs(n - 121148) < 3))
        g[k] = (0.5, 0.15)
    edit(root, "west-park", fn)


run("X1 grass under a neighbour's step", across, (), under_step_grassed)
run("R0 reads, unbroken", reads, ("nursery-lane",), None)
run("R1 grass round the cars", reads, ("nursery-lane",), lambda r: edit(r, "nursery-lane", bare_cars))
