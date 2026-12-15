"""Candidate cameras at buildings' roofs, from the street: for each way id (in a captured building_meshes call), the
outline's centroid, and eyes at distances D from it towards the nearest street surface point (and swung by S degrees),
looking at the centroid at the roof's height. Written as a camera file and checked with cameras.py on `checkout`'s
build.

usage: python -I aim_roofs.py <checkout> <bm pkl> <out.json> <issue> id[:look_h] [...]
"""
import json
import math
import pickle
import subprocess
import sys
from pathlib import Path

import shapely
from shapely.ops import nearest_points

checkout, pkl, out, issue = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), int(sys.argv[4])
sys.path.insert(0, str(checkout / "pipeline"))
args, kwargs = pickle.load(open(pkl, "rb"))
ways, region = args[0], args[1]
street = kwargs.get("street")
by_id = {w.id: w for w in ways}
cams = []
for spec in sys.argv[5:]:
    f = spec.split(":")
    wid = int(f[0])
    h = float(f[1]) if len(f) > 1 else 4.0
    p = by_id[wid].polygon()
    c = p.centroid
    q = nearest_points(street, c)[0]
    b = math.atan2(q.x - c.x, q.y - c.y)  # bearing from the centroid to the street
    for d in (14.0, 20.0):
        for sw in (0, -30, 30):
            a = b + math.radians(sw)
            fe, fn = c.x + d * math.sin(a), c.y + d * math.cos(a)
            cams.append({"id": f"w{wid}-d{int(d)}-s{'m' if sw < 0 else 'p'}{abs(sw)}",
                         "from": f"{fe:.1f},{fn:.1f},1.7", "look": f"{c.x:.1f},{c.y:.1f},{h}"})
out.write_text(json.dumps({"issue": issue, "lane": "buildings", "what": "aiming candidates", "cameras": cams},
                          indent=1))
py = Path(r"C:\source\vuckfield-buildings\pipeline\.venv\Scripts\python.exe")
r = subprocess.run([str(py), "-I", str(checkout / "unreal" / "Scripts" / "cameras.py"), "check", str(out)],
                   capture_output=True, text=True, cwd=str(checkout))
print(r.stdout[-15000:], r.stderr[-3000:])
