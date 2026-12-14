"""#156 smoke: the water map from textures, the test valley's water through _export and name_images."""
import json
import struct
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline\tests")
from vuckfield import build, glb, meshes, textures, water  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
t = time.time()
base, nrm, orm = textures.maps("water")
print("made in", round(time.time() - t, 2), "s", base, nrm.size, nrm.mode, orm)
nrm.save(out / "T_water_N.png")
a = np.asarray(nrm, float) / 255 * 2 - 1
print("norm range", np.linalg.norm(a, axis=-1).min(), np.linalg.norm(a, axis=-1).max(), "z min", a[..., 2].min())
print("slope rms", np.sqrt(((a[..., 0] / a[..., 2]) ** 2 + (a[..., 1] / a[..., 2]) ** 2).mean()))

import test_water  # noqa: E402

r, surf, pieces, profiles, flats, m = test_water.built()
print("uv", m.visual.uv[:3], "material", m.visual.material.name, m.visual.material.normalTexture.size)
info = build._export([m], out / "water.glb", "Water")
data = (out / "water.glb").read_bytes()
jl = struct.unpack("<I", data[12:16])[0]
doc = json.loads(data[20:20 + jl])
print(json.dumps(doc["materials"]), json.dumps(doc.get("textures")), json.dumps(doc.get("images")), doc.get("samplers"))
print(doc["meshes"][0]["primitives"][0]["attributes"])
