"""Capture building_meshes' inputs for a region (the buildings.glb call), then stop the build.

usage: python -I capture.py <region> <out_dir>
Writes <out_dir>/<region>.pkl: dict(args, kwargs). The build's other outputs go to <out_dir>/<region>/ (not build/).
"""
import pickle
import sys
from pathlib import Path

from vuckfield import build, meshes


class Captured(Exception):
    pass


def main():
    region, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    real = meshes.building_meshes

    def grab(*args, **kwargs):
        if kwargs.get("walls") is None:  # landmarks
            return real(*args, **kwargs)
        with open(out / f"{region}.pkl", "wb") as f:
            pickle.dump({"args": args, "kwargs": kwargs}, f, protocol=pickle.HIGHEST_PROTOCOL)
        raise Captured()

    meshes.building_meshes = grab
    build.meshes.building_meshes = grab
    try:
        build.build(region, out_dir=out / region)
    except Captured:
        print("captured", region)


if __name__ == "__main__":
    main()
