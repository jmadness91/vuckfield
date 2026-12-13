"""The worst buildings of a capm_all run, by break, one-sided and open length. usage: python -I top.py <out dir> [n]"""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
rows = []
for p in sorted(out.glob("*.json")):
    d = json.loads(p.read_text())
    rows += [dict(r, region=p.stem) for r in d["rows"]]
for key, get in (("break", lambda r: r["kinds"].get("break", 0.0)), ("other", lambda r: r["kinds"].get("other", 0.0)),
                 ("one_sided", lambda r: r["one_sided_m"]), ("open", lambda r: r["open_m"])):
    print("==", key)
    for r in sorted(rows, key=get, reverse=True)[:n]:
        if get(r) <= 0:
            break
        xy = r["open_xy"][:1] if key == "open" else r["one_xy"][:1]
        print(f"  {get(r):6.2f} {r['region']:14s} {r['id']:>10} gap {r['open_gap']:.3f} {xy}")
