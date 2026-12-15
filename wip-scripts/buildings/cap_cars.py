"""Capture cars.place's inputs (the second call: the ground as drawn with the drives) for a region, then stop.

usage: python -I cap_cars.py <checkout> <region> <out.pkl>
"""
import pickle
import sys
import time
from pathlib import Path

checkout, region, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import build, cars  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__


class Captured(Exception):
    pass


real = cars.place


def grab(*args, **kwargs):
    if "drives" in kwargs:  # the first call: the drives' spots
        return real(*args, **kwargs)
    with open(out, "wb") as f:
        pickle.dump((args, kwargs), f, protocol=pickle.HIGHEST_PROTOCOL)
    raise Captured


cars.place = grab
t = time.time()
try:
    build.build(region, out_dir=Path(out).parent / f"capbuild-{region}")
except Captured:
    print(f"captured {region} in {time.time() - t:.0f} s -> {out}")
else:
    raise SystemExit("cars.place was never called a second time")
