"""Buildings whose open cap length dropped between two capm_all runs. usage: python -I opendrop.py <a> <b>"""
import json
import sys
from pathlib import Path


def load(d):
    rows = {}
    for p in sorted(Path(d).glob("*.json")):
        for r in json.loads(p.read_text())["rows"]:
            rows[(p.stem, r["id"])] = r
    return rows


A, B = load(sys.argv[1]), load(sys.argv[2])
out = sorted(((A[k]["open_m"] - B[k]["open_m"], k, A[k]["faces"], B[k]["open_m"]) for k in A if k in B
              and A[k]["open_m"] - B[k]["open_m"] > 1e-3), reverse=True)
print(len(out), "buildings, dropped", round(sum(o[0] for o in out), 2))
for o in out[:25]:
    print(f"  {o[0]:.3f} {o[1][0]:14s} {o[1][1]:>10} faces {o[2]} left {o[3]:.3f}")
