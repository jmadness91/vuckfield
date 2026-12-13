"""Reviewer #100: named buildings' rows in capm outputs, and per region the open-edge / break totals and the biggest.
usage: python -I rows.py <out dir A> <out dir B> [region:id ...]"""
import json
import sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2])


def load(d):
    rows = {}
    for p in sorted(d.glob("*.json")):
        for r in json.loads(p.read_text())["rows"]:
            rows[(p.stem, r["id"])] = r
    return rows


ra, rb = load(A), load(B)
for spec in sys.argv[3:]:
    reg, wid = spec.split(":")
    k = (reg, int(wid))
    for name, rr in (("A", ra), ("B", rb)):
        r = rr.get(k)
        print(spec, name, None if r is None else {x: r[x] for x in ("apex_m", "kinds", "one_sided_m", "open_m",
                                                                   "open_gap", "open_xy", "break_xy", "faces")})
for name, rr in (("A", ra), ("B", rb)):
    top = sorted(rr.items(), key=lambda kv: -kv[1]["open_m"])[:8]
    print(name, "largest open:", [(k[0], k[1], v["open_m"], v["open_gap"]) for k, v in top])
    top = sorted(rr.items(), key=lambda kv: -kv[1]["kinds"].get("break", 0))[:8]
    print(name, "largest break:", [(k[0], k[1], round(v["kinds"].get("break", 0), 2)) for k, v in top])
new_open = [(k, rb[k]["open_m"]) for k in rb if rb[k]["open_m"] > (ra.get(k, {}).get("open_m", 0.0)) + 0.05]
print("buildings whose open edges grew > 5 cm:", len(new_open), sorted(new_open, key=lambda x: -x[1])[:10])
