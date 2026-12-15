"""Over every roof D183.1 reads elsewhere (reads.json, new=True): its roof fitted alone at main's read and at D183.1's,
as shapes: lean-to wings (shed, shed_x), flat wings, lowest eave. Tallies the transitions.

usage: python -I -B census.py <copy> <cache dir> <reads.json> region [...]
"""
import json
import math
import sys
from collections import Counter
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

reads = json.loads(Path(sys.argv[3]).read_text())


def parts(r):
    if r is None:
        return None
    ws = r.wings or (r,)
    return dict(shape=r.shape, lean=sum(w.shape in ("shed", "shed_x") for w in ws),
                flat=sum(w.shape == "flat" for w in ws), n=len(ws), eave=min(w.eave for w in ws),
                ridge=max(w.eave + w.rise for w in ws))


tally = Counter()
for rid in sys.argv[4:]:
    ids = [r["id"] for r in reads[rid]["rows"] if r["new"]]
    if not ids:
        continue
    region, dtm, dsm, ways = rr.region_buildings(rid)
    by_id = {w.id: w for w in ways}
    for wid in ids:
        w = by_id[wid]
        args = (w, dtm, dsm, wid not in rr.UNSEEN[rid], rr.SHIFTS[rid].get(wid, (0.0, 0.0)), rr.TOPS[rid])
        new = parts(roofs.fit_roof(*args, replaced=wid in rr.REPLACED[rid]))
        g = roofs.REACH_GAIN
        roofs.REACH_GAIN = math.inf
        old = parts(roofs.fit_roof(*args, replaced=wid in rr.REPLACED[rid]))
        roofs.REACH_GAIN = g
        if old is None or new is None:
            tally["none"] += 1
            continue
        tally["roofs"] += 1
        tally["lean before"] += old["lean"] > 0
        tally["lean after"] += new["lean"] > 0
        tally["new lean-to"] += old["lean"] == 0 and new["lean"] > 0
        tally["lean-to gone"] += old["lean"] > 0 and new["lean"] == 0
        tally["flat wing before"] += old["flat"] > 0 and old["n"] > 1
        tally["flat wing after"] += new["flat"] > 0 and new["n"] > 1
        tally["one plain roof after"] += new["n"] <= 2 and new["lean"] == 0 and new["flat"] == 0
        tally["eave down > 0.5 m"] += new["eave"] < old["eave"] - 0.5
        tally["eave up > 0.5 m"] += new["eave"] > old["eave"] + 0.5
        tally["ridge up > 0.5 m"] += new["ridge"] > old["ridge"] + 0.5
        tally["ridge down > 0.5 m"] += new["ridge"] < old["ridge"] - 0.5
        flag = []
        if old["lean"] == 0 and new["lean"] > 0:
            flag.append("NEW LEAN-TO")
        if abs(new["ridge"] - old["ridge"]) > 1.0:
            flag.append(f"RIDGE {new['ridge'] - old['ridge']:+.2f}")
        if new["eave"] < old["eave"] - 0.5:
            flag.append(f"EAVE {new['eave'] - old['eave']:+.2f}")
        print(f"{rid}/{wid} {old['shape']}/{old['n']} lean {old['lean']} flat {old['flat']} eave {old['eave']:.2f} "
              f"ridge {old['ridge']:.2f} -> {new['shape']}/{new['n']} lean {new['lean']} flat {new['flat']} eave "
              f"{new['eave']:.2f} ridge {new['ridge']:.2f} {' '.join(flag)}", flush=True)
print(dict(tally))
