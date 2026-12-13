"""Per building, two capm_all runs compared: ridge length lost / gained and open length, the biggest first.
usage: python -I cmp.py <base out> <new out> [n]"""
import json
import sys
from pathlib import Path

a, b = Path(sys.argv[1]), Path(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 15


def load(d):
    rows = {}
    for p in sorted(d.glob("*.json")):
        for r in json.loads(p.read_text())["rows"]:
            rows[(p.stem, r["id"])] = r
    return rows


A, B = load(a), load(b)
diff = []
for k in set(A) | set(B):
    ra, rb = A.get(k), B.get(k)
    ga = ra["kinds"].get("ridge", 0.0) if ra else 0.0
    gb = rb["kinds"].get("ridge", 0.0) if rb else 0.0
    diff.append((gb - ga, k, ra and ra["kinds"], rb and rb["kinds"]))
diff.sort()
print("lost ridge, total", round(sum(d for d, *_ in diff if d < 0), 2), "gained", round(sum(d for d, *_ in diff if d > 0), 2))
for d, k, ka, kb in diff[:n]:
    print(f"  {d:7.2f} {k[0]:14s} {k[1]:>10}  {ka} -> {kb}")
print("gained")
for d, k, ka, kb in diff[::-1][:5]:
    print(f"  {d:7.2f} {k[0]:14s} {k[1]:>10}  {ka} -> {kb}")
