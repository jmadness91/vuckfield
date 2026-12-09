"""Run building_meshes on captured inputs (capture.py) and measure #83/#80/#84c.

usage: python -I measure.py <capture.pkl> [<pipeline dir to import vuckfield from>]
Prints: front doors, doors kept low, facade area below v = 0 (non-clad facades), area by material, the
storey heights' spread, and the time taken.
"""
import pickle
import sys
import time

if len(sys.argv) > 2:
    sys.path.insert(0, sys.argv[2])

import numpy as np  # noqa: E402

from vuckfield import meshes, roofs, textures  # noqa: E402


def main():
    cap = pickle.load(open(sys.argv[1], "rb"))
    args, kw = cap["args"], dict(cap["kwargs"])
    stats = {}
    kw["stats"] = stats
    t = time.time()
    out = meshes.building_meshes(*args, **kw)
    took = time.time() - t
    print("roofs from", roofs.__file__)
    print(f"building_meshes: {took:.1f} s, {len(out)} materials")
    print("front_doors", stats.get("front_doors"), "doors_kept_low", stats.get("doors_kept_low"))
    below = 0.0
    area = {}
    for m in out:
        name = m.visual.material.name[2:]
        area[name] = area.get(name, 0.0) + float(m.area)
        if name.startswith(("facade_", "shopfront_", "door_")) and name not in textures.MIRROR_V:
            uv = m.visual.uv
            v = uv[m.faces][:, :, 1].min(axis=1)
            tile = meshes._tile(name)
            tv = tile[1] if isinstance(tile, tuple) else tile
            below += float(m.area_faces[v < -1e-6 / tv].sum())
    print(f"facade/shopfront/door area below v = 0 (non-clad): {below:.1f} m2")
    for k in sorted(area):
        if not k.startswith(("roof", "tree")):
            print(f"  {k:24s} {area[k]:10.0f} m2")
    if hasattr(roofs, "_storey_height"):
        ways, fitted = args[0], args[3]
        hs = []
        for w in ways:
            r = fitted.get(w.id)
            if r is None:
                continue
            e = max([r.eave, *(x.eave for x in r.wings)])
            hs.append(roofs._storey_height(e))
        hs = np.array(hs)
        print("storey heights (top eave, from the roof's ground):",
              {f"{lo:.1f}": int(((hs >= lo) & (hs < lo + 0.1)).sum()) for lo in np.arange(2.4, 3.01, 0.1)})


if __name__ == "__main__":
    main()
