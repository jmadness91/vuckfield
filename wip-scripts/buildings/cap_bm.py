"""Capture meshes.building_meshes' inputs (the main call, with stats) for a region, pickled, then stop the build.

usage: python -I cap_bm.py <checkout> <region> <out.pkl>
"""
import pickle
import sys
import time
from pathlib import Path

checkout, region, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import build, meshes  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__


class Captured(Exception):
    pass


real = meshes.building_meshes


def grab(*args, **kwargs):
    if "stats" not in kwargs:
        return real(*args, **kwargs)
    with open(out, "wb") as f:
        pickle.dump((args, kwargs), f, protocol=pickle.HIGHEST_PROTOCOL)
    raise Captured


meshes.building_meshes = grab
t = time.time()
try:
    build.build(region, out_dir=Path(out).parent / f"capbuild-{region}")
except Captured:
    print(f"captured {region} in {time.time() - t:.0f} s -> {out}")
else:
    raise SystemExit("building_meshes was never called with stats")
