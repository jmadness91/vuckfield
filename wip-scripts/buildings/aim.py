"""Candidate cameras at a facade wall: for each (id, mid E, N, outward bearing, look height[, eye height[, distances[,
swings]]]), cameras at those distances and swings along its outward normal, written as a camera file and checked with
cameras.py on a build.

usage: python -I aim.py <checkout> <out.json> id:E:N:bearing:look_h[:eye_h[:d1,d2,..[:s1,s2,..]]] [...]
"""
import json
import math
import subprocess
import sys
from pathlib import Path

checkout, out = Path(sys.argv[1]), Path(sys.argv[2])
cams = []
for spec in sys.argv[3:]:
    f = spec.split(":")
    cid, e, n, b, h = f[0], *map(float, f[1:5])
    eye = float(f[5]) if len(f) > 5 else 1.7
    ds = [float(x) for x in f[6].split(",")] if len(f) > 6 else [8.0, 12.0, 16.0]
    sws = [int(x) for x in f[7].split(",")] if len(f) > 7 else [0, -25, 25]
    for d in ds:
        for sw in sws:
            a = math.radians(b + sw)
            fe, fn = e + d * math.sin(a), n + d * math.cos(a)
            cams.append({"id": f"{cid}-d{int(d)}-s{'m' if sw < 0 else 'p'}{abs(sw)}",
                         "from": f"{fe:.1f},{fn:.1f},{eye}", "look": f"{e:.1f},{n:.1f},{h}"})
out.write_text(json.dumps({"issue": 153, "lane": "buildings", "what": "aiming candidates", "cameras": cams},
                          indent=1))
py = checkout / "pipeline" / ".venv" / "Scripts" / "python.exe"
r = subprocess.run([str(py), "-I", str(checkout / "unreal" / "Scripts" / "cameras.py"), "check", str(out)],
                   capture_output=True, text=True, cwd=str(checkout))
print(r.stdout[-12000:], r.stderr[-3000:])
for c in cams:
    print("cam", c["id"], c["from"], c["look"])
