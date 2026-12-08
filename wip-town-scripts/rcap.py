"""Capture a build's inputs to rail.build (#51, #64): the ground beyond as it was, the shaped heights, the spared
vertices, the warped ways, the DSM, the street plan. Usage: python -I rcap.py <pipeline dir> <out dir> <region>"""
import pickle, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from vuckfield import build, meshes, rail, streets
out, rid = Path(sys.argv[2]), sys.argv[3]
seen = {}
init, shape, rbuild = meshes.GroundBeyond.__init__, streets.shape, rail.build
class Stop(Exception):
    pass
def remember(self, *a, **k):
    init(self, *a, **k)
    seen.setdefault("beyond", self)
def grab_shape(grid, plan, world_area=None, spare=None):
    level, shaped = shape(grid, plan, world_area, spare)
    seen.update(plan=plan, world_area=world_area, spare=spare, level=level, shaped=shaped)
    return level, shaped
def grab_rail(ways, region, surface, dsm, beyond=None):
    seen.update(ways=ways, region=region, dsm=dsm)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{rid}.pkl").write_bytes(pickle.dumps(seen))
    raise Stop
meshes.GroundBeyond.__init__, streets.shape, rail.build = remember, grab_shape, grab_rail
try:
    build.build(rid, out_dir=out / "tmp" / rid)
except Stop:
    print("captured", rid)
