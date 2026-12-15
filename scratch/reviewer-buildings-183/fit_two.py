"""Roofs as fitted alone (roofs.fit_roof, as the build passes it) at D183.1's read and at main's (REACH_GAIN = inf), and
after #96's sharing among the given ways' region (meshes.shared_roofs over the whole region), for given ways.

usage: python -I -B fit_two.py <copy> <cache dir> <region> <way id> [...]
"""
import math
import sys
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
sys.path.insert(0, str(copy / "pipeline" / "tools"))
import vuckfield  # noqa: E402
from vuckfield import region as region_mod  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
region_mod.CACHE_DIR = Path(sys.argv[2])
import roof_report as rr  # noqa: E402
from vuckfield import roofs  # noqa: E402

rid = sys.argv[3]
region, dtm, dsm, ways = rr.region_buildings(rid)
by_id = {w.id: w for w in ways}


def show(r):
    if r is None:
        return "None (default roof)"
    ws = "; ".join(f"{w.shape} eave {w.eave:.2f} ridge {w.ridge:.2f}" for w in r.wings)
    return f"{r.shape} ground {r.ground:.2f} eave {r.eave:.2f} rise {r.rise:.2f} [{ws}]"


for wid in map(int, sys.argv[4:]):
    w = by_id[wid]
    args = (w, dtm, dsm, wid not in rr.UNSEEN[rid], rr.SHIFTS[rid].get(wid, (0.0, 0.0)), rr.TOPS[rid])
    new = roofs.fit_roof(*args, replaced=wid in rr.REPLACED[rid])
    gain = roofs.REACH_GAIN
    roofs.REACH_GAIN = math.inf
    old = roofs.fit_roof(*args, replaced=wid in rr.REPLACED[rid])
    roofs.REACH_GAIN = gain
    print(f"{rid}/{wid} {w.tags.get('name') or w.tags.get('addr:housenumber')} {w.tags.get('addr:street', '')}")
    print(f"   main : {show(old)}")
    print(f"   D183 : {show(new)}")
