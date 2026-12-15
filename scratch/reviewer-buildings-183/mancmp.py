"""Two builds' manifests, region by region: every leaf that differs (counts, files' triangles, roof seam pairs, ...),
skipping times and the inputs record. And each region's files (glb, json) whose bytes differ.

usage: python -I mancmp.py <A regions> <B regions> region [...]
"""
import hashlib
import json
import sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2])
SKIP = {"built_at", "made", "seconds"}


def leaves(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in SKIP:
                continue
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list) and len(x) <= 12 and all(not isinstance(v, (dict, list)) for v in x):
        yield path, tuple(x)
    elif isinstance(x, list):
        if path.endswith("roof_seam_pairs") or path.endswith("building_ids"):
            yield path, tuple(sorted(map(json.dumps, x)))
        else:
            for i, v in enumerate(x):
                yield from leaves(v, f"{path}[{i}]")
    else:
        yield path, x


for rid in sys.argv[3:]:
    ma = dict(leaves(json.loads((A / rid / "manifest.json").read_text())))
    mb = dict(leaves(json.loads((B / rid / "manifest.json").read_text())))
    diff = sorted(k for k in set(ma) | set(mb) if ma.get(k) != mb.get(k))
    print(f"== {rid}: {len(diff)} manifest leaves differ")
    for k in diff:
        a, b = ma.get(k), mb.get(k)
        if isinstance(a, tuple) and isinstance(b, tuple) and len(a) > 12:
            print(f"  {k}: {len(a)} -> {len(b)}; lost {sorted(set(a) - set(b))[:6]} new {sorted(set(b) - set(a))[:6]}")
        else:
            print(f"  {k}: {a} -> {b}")
    files = sorted({p.name for p in (A / rid).iterdir()} | {p.name for p in (B / rid).iterdir()})
    moved = []
    for f in files:
        if f in ("manifest.json", "inputs.json", "alignment.json") or f.endswith(".png"):
            continue
        pa, pb = A / rid / f, B / rid / f
        if not pa.exists() or not pb.exists():
            moved.append(f"{f} ({'only B' if pb.exists() else 'only A'})")
        elif hashlib.md5(pa.read_bytes()).digest() != hashlib.md5(pb.read_bytes()).digest():
            moved.append(f)
    print(f"  files differing: {moved}")
