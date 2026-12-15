"""Roofs that changed between two `roof_report.py fit` outputs: new and lost keys, and those whose shape, wings or
heights moved, by region.

usage: python -I rr_diff.py before.json after.json
"""
import json
import sys
from collections import Counter

a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
print("only before:", sorted(set(a) - set(b)))
print("only after:", sorted(set(b) - set(a)))
moved = Counter()
for k in sorted(set(a) & set(b)):
    x, y = a[k], b[k]
    if x != y:
        keys = [f for f in x if x.get(f) != y.get(f)]
        if keys == ["rms"] or set(keys) <= {"rms", "cover", "n"}:
            continue
        moved[k.split("/")[0]] += 1
        print(k, {f: (x.get(f), y.get(f)) for f in keys if f in ("shape", "eave", "rise", "wings")})
print(dict(moved), sum(moved.values()))
if len(sys.argv) > 3:
    k = sys.argv[3]
    print(json.dumps(a.get(k))[:400], "\n", json.dumps(b.get(k))[:400])
