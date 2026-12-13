"""#100: capture each region's `meshes.shared_roofs` call (it reads roofs.crease_length, which #100 changes) with a
code copy's pipeline, stopping the build there; or, with --run, run the captured calls through a code root and save
what they return, so two codes' results can be compared. Below-normal priority, one region at a time.

usage: python -I capshared.py <copy> <worktree> <CAP_DIR> region [region ...]
       python -I capshared.py --run <code root> <CAP_DIR> <OUT_DIR>"""
import ctypes
import os
import pickle
import sys
import time
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
os.environ["VUCKFIELD_PHOTOS"] = "0"
if sys.argv[1] == "--run":
    code, cap, out = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    sys.path.insert(0, str(code / "pipeline"))
    import vuckfield  # noqa: E402
    from vuckfield import meshes  # noqa: E402
    assert Path(vuckfield.__file__).resolve().is_relative_to((code / "pipeline").resolve()), vuckfield.__file__
    out.mkdir(parents=True, exist_ok=True)
    for p in sorted(cap.glob("*.pkl")):
        d = pickle.load(open(p, "rb"))
        args, kw = d["args"], d["kwargs"]
        stats = {}
        args = list(args)
        if len(args) >= 7:
            args[6] = stats
        else:
            kw["stats"] = stats
        t = time.time()
        got = meshes.shared_roofs(*args, **kw)
        pickle.dump({"roofs": got, "stats": stats}, open(out / p.name, "wb"))
        print(p.stem, len(got), {k: v for k, v in stats.items() if k.startswith("refused")},
              f"{time.time() - t:.0f} s", flush=True)
    sys.exit(0)
copy, tree, cap = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(copy / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import build, meshes, region  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((copy / "pipeline").resolve()), vuckfield.__file__
region.BUILD_DIR = tree / "build" / "regions"
cap.mkdir(parents=True, exist_ok=True)


class Got(Exception):
    pass


def grab(*args, **kwargs):
    with open(cap / f"{rid}.pkl", "wb") as f:
        pickle.dump({"args": args, "kwargs": kwargs}, f, protocol=pickle.HIGHEST_PROTOCOL)
    raise Got


meshes.shared_roofs = grab
for rid in sys.argv[4:]:
    t = time.time()
    try:
        build.build(rid, out_dir=cap / "out" / rid)
        print(f"{rid}: NOT captured", flush=True)
    except Got:
        print(f"{rid}: captured, {time.time() - t:.0f} s", flush=True)
