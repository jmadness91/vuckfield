"""#100: capture each region's buildings.glb call (building_meshes' args and kwargs) with a code copy's pipeline
(a `git archive` copy of main), stopping the build there. Neighbours' alignments are read from the worktree's build
(read only); outputs go to CAP_DIR/out (never build/). Below-normal priority, one region at a time (a --jobs 1 build).

usage: python -I capmain.py <copy> <worktree> <CAP_DIR> region [region ...]   ->   CAP_DIR/<region>.pkl"""
import ctypes
import os
import pickle
import sys
import time
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
os.environ["VUCKFIELD_PHOTOS"] = "0"
copy, tree, cap = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(copy / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import build, meshes, region  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((copy / "pipeline").resolve()), vuckfield.__file__
region.BUILD_DIR = tree / "build" / "regions"
cap.mkdir(parents=True, exist_ok=True)
real = meshes.building_meshes


class Got(Exception):
    pass


def grab(*args, **kwargs):
    if kwargs.get("walls") is not None:  # the buildings.glb call (landmarks pass none)
        with open(cap / f"{args[1].id}.pkl", "wb") as f:
            pickle.dump({"args": args, "kwargs": kwargs}, f, protocol=pickle.HIGHEST_PROTOCOL)
        raise Got
    return real(*args, **kwargs)


meshes.building_meshes = grab
for rid in sys.argv[4:]:
    t = time.time()
    try:
        build.build(rid, out_dir=cap / "out" / rid)
        print(f"{rid}: NOT captured", flush=True)
    except Got:
        print(f"{rid}: captured, {time.time() - t:.0f} s", flush=True)
