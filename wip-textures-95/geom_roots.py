"""buildings.glb from captured inputs into <root>/build/regions/<r>/ (VUCKFIELD_PHOTOS=0: geometry is what is
measured), with the cap sliver rule off ('off') or as coded ('on'). usage: python -I geom_roots.py <cap dir> <root>
off|on <region>..."""
import pickle
import sys
from pathlib import Path

from vuckfield import build, meshes, roofs

cap, root, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
if mode == "off":
    roofs.CAP_MIN_SLOPE_M2 = 0.0
    roofs.CAP_MIN_SLOPE_WIDTH_M = 0.0
for r in sys.argv[4:]:
    d = pickle.load(open(cap / f"{r}.pkl", "rb"))
    out = root / "build" / "regions" / r
    out.mkdir(parents=True, exist_ok=True)
    build._export(meshes.building_meshes(*d["args"], **d["kwargs"]), out / "buildings.glb", "Buildings")
    print(mode, r, flush=True)
