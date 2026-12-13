"""Every file of each region in two builds: same bytes? and the manifests' differing values.
usage: python -I files_diff.py <main regions root> <change regions root>"""
import hashlib
import json
import sys
from pathlib import Path

a_root, b_root = Path(sys.argv[1]), Path(sys.argv[2])


def flat(d, pre=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flat(v, f"{pre}{k}."))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(flat(v, f"{pre}{i}."))
    else:
        out[pre[:-1]] = d
    return out


for rd in sorted(p for p in b_root.iterdir() if p.is_dir()):
    ad = a_root / rd.name
    names = sorted({p.name for p in rd.iterdir()} | {p.name for p in ad.iterdir()})
    diff = []
    for n in names:
        if n in ("inputs.json",):
            continue
        pa, pb = ad / n, rd / n
        if not pa.exists() or not pb.exists():
            diff.append(f"{n}: only in {'change' if pb.exists() else 'main'}")
            continue
        if hashlib.sha256(pa.read_bytes()).digest() != hashlib.sha256(pb.read_bytes()).digest():
            diff.append(f"{n} ({pa.stat().st_size}->{pb.stat().st_size} B, {pb.stat().st_size - pa.stat().st_size:+d})")
    print(rd.name, "differs:", diff)
    ma, mb = flat(json.loads((ad / "manifest.json").read_text())), flat(json.loads((rd / "manifest.json").read_text()))
    for k in sorted(set(ma) | set(mb)):
        if ma.get(k) != mb.get(k) and "time" not in k and "seconds" not in k and "made" not in k:
            print(f"   manifest {k}: {ma.get(k)} -> {mb.get(k)}")
