"""A preview-only build copy with other roof kinds: copies build/regions/<r> for each region into <out>/regions/<r>
and rewrites its buildings.glb from the captured building_meshes inputs, with photos.KINDS entries replaced.
usage: python -I variant.py <repo build dir> <cap dir> <out build dir> '<json: {"roof_clay": {"stretch": 1.5}}>' <r>..."""
import dataclasses
import json
import pickle
import shutil
import sys
from pathlib import Path

from vuckfield import build, meshes, photos, textures

src, cap, out, changes = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), json.loads(sys.argv[4])
for kind, fields in changes.items():
    photos.KINDS[kind] = dataclasses.replace(photos.KINDS[kind], **fields)
textures.clear_caches()
if (src / "world").exists() and not (out / "world").exists():
    shutil.copytree(src / "world", out / "world")
for r in sys.argv[5:]:
    dst = out / "regions" / r
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src / "regions" / r, dst)
    d = pickle.load(open(cap / f"{r}.pkl", "rb"))
    parts = meshes.building_meshes(*d["args"], **d["kwargs"])
    build._export(parts, dst / "buildings.glb", "Buildings")
    print("wrote", dst / "buildings.glb", flush=True)
