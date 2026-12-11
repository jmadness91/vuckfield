"""#106: capture a region's buildings.glb call (building_meshes' args and kwargs) with the textures worktree's code
(its fitted roofs carry Wing.shared) and stop the build there. Builds into a scratch out_dir (never build/).

usage: python -I cap106.py CAP_DIR region [region ...]   ->   CAP_DIR/<region>.pkl = dict(args, kwargs)"""
import pickle
import sys
import time
from pathlib import Path

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import build, meshes  # noqa: E402

assert "vuckfield-textures" in meshes.__file__, meshes.__file__
cap = Path(sys.argv[1])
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
for region in sys.argv[2:]:
    t = time.time()
    try:
        build.build(region, out_dir=cap / "out" / region)
    except Got:
        print(f"{region}: captured, {time.time() - t:.0f} s", flush=True)
