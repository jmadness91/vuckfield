"""#159: can the built tests fail? Each runs on a copy of west-park's build (and forge-rise's) with the grass broken:
B1 grass everywhere (no bare); B2 the manifest key gone; B3 TEXCOORD_1 renamed away; B4 forge-rise's seam grass
changed. Each must fail; the unbroken copy must pass.   python -I builtmut159.py"""
import json
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline\tests")
import regions  # noqa: E402
import test_ground as T  # noqa: E402

SRC = Path(r"c:\source\vuckfield-textures\build\regions")


def edit_glb(path, fn):
    data = bytearray(path.read_bytes())
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    start = 20 + jl + 8
    new_doc = fn(doc, data, start)
    body = json.dumps(new_doc if new_doc is not None else doc).encode()
    body += b" " * (-len(body) % 4)
    rest = bytes(data[20 + jl:])
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(body) + len(rest)) + struct.pack("<II", len(body), 0x4E4F534A)
                     + body + rest)


def grass_view(doc):
    a = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_1"]]
    v = doc["bufferViews"][a["bufferView"]]
    return v.get("byteOffset", 0) + a.get("byteOffset", 0), a["count"]


def everywhere(doc, data, start):
    off, k = grass_view(doc)
    data[start + off:start + off + 8 * k] = np.full((k, 2), 0.5, np.float32).tobytes()


def half_bare(doc, data, start):  # every other bare vertex grassed: the bare share still in the test's range
    off, k = grass_view(doc)
    g = np.frombuffer(bytes(data[start + off:start + off + 8 * k]), np.float32).reshape(k, 2).copy()
    z = np.nonzero(g[:, 0] == 0)[0][::2]
    g[z] = 0.5
    data[start + off:start + off + 8 * k] = g.tobytes()


def renamed(doc, data, start):
    att = doc["meshes"][0]["primitives"][0]["attributes"]
    att["_grass"] = att.pop("TEXCOORD_1")
    return doc


def nudged(doc, data, start):
    off, k = grass_view(doc)
    g = np.frombuffer(bytes(data[start + off:start + off + 8 * k]), np.float32).reshape(k, 2).copy()
    g[:, 1] = np.clip(g[:, 1] + 0.01, 0, 1)
    data[start + off:start + off + 8 * k] = g.tobytes()


def run(name, test, args, breaks):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for r in ("west-park", "forge-rise"):
            shutil.copytree(SRC / r, root / r)
        if breaks:
            breaks(root)
        orig_path, orig_built = regions.path, regions.built
        regions.path = lambda rid: root / rid
        regions.built = lambda rid: rid in ("west-park", "forge-rise")
        T.world.load_definition = lambda *a, _o=T.world.load_definition: {**_o(*a), "regions": ["west-park", "forge-rise"]}
        try:
            test(*args)
            print(f"{name}: passed")
        except Exception as e:  # noqa: BLE001
            print(f"{name}: FAILED ({type(e).__name__}: {str(e)[:120]})")
        finally:
            regions.path, regions.built = orig_path, orig_built


under = T.test_built_terrain_grows_grass_and_none_under_what_is_drawn_over_it
seams = T.test_seams_share_their_ground_colour_and_grass
run("B0 under, unbroken", under, ("west-park",), None)
run("B0 seams, unbroken", seams, (), None)
run("B1 grass everywhere", under, ("west-park",), lambda r: edit_glb(r / "west-park" / "terrain.glb", everywhere))
run("B1b grass under half the drawn", under, ("west-park",), lambda r: edit_glb(r / "west-park" / "terrain.glb", half_bare))


def no_key(root):
    p = root / "west-park" / "manifest.json"
    m = json.loads(p.read_text())
    del m["files"]["terrain"]["grass"]
    p.write_text(json.dumps(m))


run("B2 no manifest key", under, ("west-park",), no_key)
run("B3 not TEXCOORD_1", under, ("west-park",), lambda r: edit_glb(r / "west-park" / "terrain.glb", renamed))
run("B4 seam grass differs", seams, (), lambda r: edit_glb(r / "forge-rise" / "terrain.glb", nudged))
