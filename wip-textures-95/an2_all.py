"""Buildings' reviewer's analyse2.py on every region with a given pipeline copy, at below-normal priority, one process
per region (its script reads sys.argv), outputs in s4/an2/. Then its total.py's summary over them.
usage: python -I an2_all.py <code dir> <out dir>"""
import ctypes
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
RV = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\rv95")
code, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
regions = sorted(p.stem for p in RV.glob("*.pkl"))
procs = []
for r in regions:
    procs.append(subprocess.Popen([sys.executable, "-I", str(RV / "analyse2.py"), code, r, str(RV / f"{r}.pkl"),
                                   str(out / f"{r}_an2.json")], stdout=subprocess.DEVNULL, stderr=open(out / f"{r}.err", "w")))
    if len(procs) >= 3:
        procs.pop(0).wait()
for p in procs:
    p.wait()
T = Counter()
worst = []
for p in sorted(out.glob("*_an2.json")):
    d = json.loads(p.read_text())
    rows = d["rows"]
    capped = [r for r in rows if r["cap_tris"]]
    tiled = [r for r in rows if r["material"] in ("roof_clay", "roof_slate")]
    T["tiled"] += len(tiled)
    T["tiled_capped"] += sum(1 for r in tiled if r["cap_tris"])
    T["crease_m"] += d["crease_km"] * 1000
    T["overlap_pairs"] += len(d["overlaps"])
    T["cross"] += len(d["cross"])
    for k in ("off_roof", "buried5", "buried1", "float_", "under_own", "top_down", "nonmanifold"):
        T[k] += sum(r.get(k, 0) for r in capped)
    T["open_bldgs"] += sum(1 for r in capped if r["open_edges"])
    T["open_m"] += sum(r["open_len"] for r in capped)
    T["inward_area"] += sum(r["inward_area"] for r in capped)
    worst += [(round(r["open_len"], 2), r["id"], p.stem[:-4]) for r in capped if r["open_edges"]]
print({k: round(v, 2) for k, v in T.items()})
print(sorted(worst, reverse=True)[:12])
